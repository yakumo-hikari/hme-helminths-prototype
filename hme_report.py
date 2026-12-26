from typing import Any, Dict, List, Optional


def _find_organism_spec(
    kb: Optional[Dict[str, Any]],
    organism_id: Optional[str],
) -> Dict[str, Any]:
  if not kb or not organism_id:
    return {}
  for org in kb.get("organisms", []):
    if org.get("organism_id") == organism_id:
      return org
  return {}


def _find_variant_spec(
    kb: Optional[Dict[str, Any]],
    organism_id: Optional[str],
    variant_id: Optional[str],
) -> Dict[str, Any]:
  org = _find_organism_spec(kb, organism_id)
  if not org:
    return {}
  variants = org.get("variants", [])
  if variant_id:
    for var in variants:
      if var.get("variant_id") == variant_id:
        return var
  return variants[0] if variants else {}


def _build_marker_labels(kb: Optional[Dict[str, Any]]) -> Dict[str, str]:
  labels: Dict[str, str] = {}
  if not kb:
    return labels
  for org in kb.get("organisms", []):
    for var in org.get("variants", []):
      for mk in var.get("markers", []):
        m_id = mk.get("marker_id")
        if m_id and m_id not in labels:
          labels[m_id] = mk.get("label_ru") or mk.get("name") or m_id
  return labels


def _format_range_bounds(range_obj: Dict[str, Any]) -> str:
  origin = range_obj.get("measurement_origin")
  if origin == "derived_from_diameter" and isinstance(
      range_obj.get("diameter_um"), dict
  ):
    d = range_obj["diameter_um"]
    return f"диаметр {d.get('min')}–{d.get('max')} мкм"

  parts: List[str] = []
  for axis, label in (("length", "длина"), ("width", "ширина")):
    spec = range_obj.get(axis)
    if isinstance(spec, dict) and (
        spec.get("min") is not None or spec.get("max") is not None
    ):
      parts.append(f"{label} {spec.get('min')}–{spec.get('max')} мкм")
  if parts:
    return ", ".join(parts)

  overall = range_obj.get("overall_size")
  if isinstance(overall, dict) and (
      overall.get("min") is not None or overall.get("max") is not None
  ):
    return f"общий размер {overall.get('min')}–{overall.get('max')} мкм"
  return "диапазон не задан"


def _compute_morphological_mismatches(
    observation: Optional[Dict[str, Any]],
    variant_spec: Dict[str, Any],
    candidate_name: str,
) -> List[Dict[str, Any]]:
  if not observation or not variant_spec:
    return []

  checks = [
      (
          "shape",
          "Форма объекта",
          observation.get("shape"),
          (variant_spec.get("shape") or {}).get("description"),
      ),
      (
          "shell_thickness",
          "Толщина оболочки",
          observation.get("shell_thickness"),
          (variant_spec.get("shell") or {}).get("thickness"),
      ),
      (
          "color",
          "Окраска",
          observation.get("color"),
          (variant_spec.get("color") or {}).get("description"),
      ),
  ]

  mismatches: List[Dict[str, Any]] = []
  for field, label, observed_val, kb_val in checks:
    if not observed_val or not kb_val:
      continue
    if observed_val != kb_val:
      mismatches.append({
          "field": field,
          "label": label,
          "observed": observed_val,
          "kb_value": kb_val,
          "message": (
              f"{label}: {observed_val}. В базе знаний для {candidate_name} "
              f"указана {kb_val}. Наблюдаемое значение не совпадает с эталонным "
              "описанием и ограничивает морфологическую совместимость кандидата."
          ),
      })
  return mismatches


def _build_size_mismatches(
    observation: Optional[Dict[str, Any]],
    anchor: Optional[Dict[str, Any]],
    variant_spec: Dict[str, Any],
    candidate_name: str,
) -> List[Dict[str, Any]]:
  if not anchor or not observation or not observation.get("calibrated_scale"):
    return []

  length_um = observation.get("length_um")
  width_um = observation.get("width_um")
  if length_um is None and width_um is None:
    return []

  kb_ranges_by_id = {
      r.get("range_id"): r
      for r in (variant_spec.get("size_ranges_um") or [])
      if isinstance(r, dict) and r.get("range_id")
  }

  measured_str = (
      f"{length_um} × {width_um} мкм"
      if length_um is not None and width_um is not None
      else f"длина={length_um}, ширина={width_um} мкм"
  )

  mismatches: List[Dict[str, Any]] = []
  for chk in anchor.get("size_checks", []):
    status = chk.get("status")
    if status not in ("outside_range", "partial_match"):
      continue
    range_id = chk.get("range_id")
    kb_range = kb_ranges_by_id.get(range_id, {})
    origin = chk.get("measurement_origin") or kb_range.get(
        "measurement_origin", "unspecified"
    )
    source_ids = chk.get("source_ids") or kb_range.get("source_ids") or []
    bounds_str = _format_range_bounds(kb_range)
    sources_str = ", ".join(source_ids) if source_ids else "источник не указан"

    if origin == "derived_from_diameter":
      origin_note = (
          f"В базе знаний используется опубликованный {bounds_str}, "
          "условно представленный по двум осям (производное от диаметра, "
          "не два независимых измерения)."
      )
    else:
      origin_note = f"Эталонный диапазон KB: {bounds_str}."

    severity_note = (
        "Это существенное ограничение морфологической совместимости."
        if status == "outside_range"
        else "Частичное расхождение по осям или границам диапазона."
    )

    mismatches.append({
        "range_id": range_id,
        "range_type": chk.get("range_type"),
        "measurement_origin": origin,
        "source_ids": source_ids,
        "status": status,
        "measured": measured_str,
        "kb_bounds": bounds_str,
        "message": (
            f"Размерные характеристики ({measured_str}) имеют статус "
            f"'{status}' относительно диапазона {range_id} ({sources_str}) "
            f"для {candidate_name}. {origin_note} {severity_note}"
        ),
    })
  return mismatches


def _collect_size_evidence(
    report: Dict[str, Any],
    anchor: Optional[Dict[str, Any]],
    conflicting_evidence: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
  """Извлекает размерные свидетельства без подмены отсутствия данных фактом проверки."""
  raw_checks: List[Dict[str, Any]] = []

  report_checks = report.get("size_checks")
  if isinstance(report_checks, list) and report_checks:
    raw_checks.extend(chk for chk in report_checks if isinstance(chk, dict))

  if anchor and isinstance(anchor.get("size_checks"), list):
    raw_checks.extend(
        chk for chk in anchor["size_checks"] if isinstance(chk, dict)
    )

  if not anchor and conflicting_evidence:
    for ev in conflicting_evidence:
      if not isinstance(ev, dict):
        continue
      org_id = ev.get("organism_id")
      for chk in ev.get("size_checks") or []:
        if not isinstance(chk, dict):
          continue
        enriched = dict(chk)
        if org_id and "organism_id" not in enriched:
          enriched["organism_id"] = org_id
        raw_checks.append(enriched)

  size_evidence: List[Dict[str, Any]] = []
  seen_keys = set()
  for chk in raw_checks:
    entry = {
        "organism_id": chk.get("organism_id"),
        "range_id": chk.get("range_id"),
        "range_type": chk.get("range_type"),
        "measurement_origin": chk.get("measurement_origin", "unspecified"),
        "source_ids": chk.get("source_ids", []),
        "status": chk.get("status"),
        "matched": chk.get("matched"),
        "reason": chk.get("reason"),
    }
    key = (
        entry["organism_id"],
        entry["range_id"],
        entry["range_type"],
        entry["status"],
        tuple(entry["source_ids"] or []),
    )
    if key in seen_keys:
      continue
    seen_keys.add(key)
    size_evidence.append(entry)
  return size_evidence


def _build_diagnostic_contradictions(
    anchor: Optional[Dict[str, Any]],
    conflicting_evidence: List[Dict[str, Any]],
) -> List[str]:
  """Объединяет противоречия ведущей гипотезы и конфликты между организмами."""
  contradictions: List[str] = []
  seen = set()

  def _add(msg: Optional[str]) -> None:
    if not msg or msg in seen:
      return
    seen.add(msg)
    contradictions.append(msg)

  if anchor:
    for msg in anchor.get("contradictions") or []:
      _add(msg)

  if conflicting_evidence:
    names = [
        f"{ev.get('scientific_name') or ev.get('organism_id')} ({ev.get('organism_id')})"
        if ev.get("organism_id")
        else str(ev.get("scientific_name") or "организм")
        for ev in conflicting_evidence
        if isinstance(ev, dict)
    ]
    if names:
      _add(
          "Конфликт характерных признаков между организмами: "
          + ", ".join(names)
          + "."
      )
    for ev in conflicting_evidence:
      if not isinstance(ev, dict):
        continue
      org_label = ev.get("scientific_name") or ev.get("organism_id") or "кандидат"
      for msg in ev.get("contradictions") or []:
        _add(f"{org_label}: {msg}")

  return contradictions


def _build_size_rationale_lines(size_evidence: List[Dict[str, Any]]) -> List[str]:
  """Формирует размерное обоснование по отдельным диапазонам без ложных обобщений."""
  if not size_evidence:
    return []

  statuses = {s.get("status") for s in size_evidence if s.get("status")}
  formatted_items: List[str] = []
  for s in size_evidence:
    src = ", ".join(s.get("source_ids") or []) or "источник не указан"
    prefix = f"{s['organism_id']}: " if s.get("organism_id") else ""
    formatted_items.append(
        f"{prefix}{s.get('range_id')} [{src}] -> {s.get('status')}"
    )

  if statuses == {"matched"}:
    return [
        "Размеры совпадают во всех проверенных диапазонах: "
        + "; ".join(formatted_items)
        + "."
    ]

  return [
      "Результаты размерных проверок по диапазонам различаются или неполны (без общего вывода о полном совпадении): "
      + "; ".join(formatted_items)
      + "."
  ]


def build_structured_report(
    report: Dict[str, Any],
    observation: Optional[Dict[str, Any]] = None,
    kb: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
  """Собирает структурированный человекочитаемый отчёт из результата движка."""
  id_status = report.get("identification_status") or (
      "identified"
      if report.get("status") == "candidate_identified"
      else ("none" if report.get("identification_level") == "none" else "uncertain")
  )
  primary = report.get("primary_hypothesis")
  confirmed_candidate = primary if id_status == "identified" else None

  leading = report.get("leading_hypothesis") or report.get(
      "morphological_hypothesis"
  )
  if leading is None and primary is not None and id_status != "identified":
    leading = primary

  anchor = confirmed_candidate or leading

  org_id = anchor.get("organism_id") if anchor else None
  org_spec = _find_organism_spec(kb, org_id)
  variant_spec = _find_variant_spec(
      kb,
      org_id,
      anchor.get("variant_id") if anchor else None,
  )
  candidate_name = anchor.get("scientific_name", "кандидата") if anchor else ""
  marker_labels = _build_marker_labels(kb)

  obs_markers = (observation or {}).get("markers") or {}
  marker_states = {
      "present": [k for k, v in obs_markers.items() if v == "present"],
      "absent": [k for k, v in obs_markers.items() if v == "absent"],
      "unobservable": [k for k, v in obs_markers.items() if v == "unobservable"],
      "not_detected": [k for k, v in obs_markers.items() if v == "not_detected"],
  }

  # Дифференциальные компараторы, возвращённые HME Engine.
  # Не смешивать их с alternative_candidates:
  # компараторы не являются целевыми организмами HME.
  comparator_hints = report.get("comparator_hints")
  if comparator_hints is None:
    comparator_hints = (report.get("llm_payload") or {}).get(
        "comparator_hints", []
    )
  comparator_hints = comparator_hints or []

  taxonomic_limitations = list(
      (org_spec.get("limitations") or {}).get("taxonomic_identification")
      or []
  )

  conflicting_evidence = report.get("conflicting_evidence", []) or []
  size_evidence = _collect_size_evidence(report, anchor, conflicting_evidence)

  morphological_mismatches = _compute_morphological_mismatches(
      observation, variant_spec, candidate_name
  )
  size_mismatches = _build_size_mismatches(
      observation, anchor, variant_spec, candidate_name
  )

  rationale: List[str] = []
  if anchor:
    confirmed_chars = anchor.get("confirmed_characteristic_markers") or []
    if confirmed_chars:
      formatted_chars = [marker_labels.get(m, m) for m in confirmed_chars]
      rationale.append(
          "Подтверждены характерные маркеры: "
          + ", ".join(formatted_chars)
          + "."
      )
    else:
      rationale.append(
          "Характерный маркер не подтверждён; оценка носит гипотетический характер."
      )
    filtered_evidence = [
        ev
        for ev in (anchor.get("matched_evidence") or [])
        if "совпадают с эталонным диапазоном" not in ev
    ]
    rationale.extend(filtered_evidence)
    rationale.extend(_build_size_rationale_lines(size_evidence))

  diagnostic_contradictions = _build_diagnostic_contradictions(
      anchor, conflicting_evidence
  )

  return {
      "identification_status": id_status,
      "confirmed_candidate": confirmed_candidate,
      "leading_hypothesis": leading,
      "rationale": rationale,
      "alternatives": report.get("alternative_candidates", []),
      "comparator_hints": comparator_hints,
      "taxonomic_limitations": taxonomic_limitations,
      "conflicting_evidence": conflicting_evidence,
      "marker_states": marker_states,
      "marker_labels": marker_labels,
      "size_evidence": size_evidence,
      "morphological_mismatches": morphological_mismatches,
      "size_mismatches": size_mismatches,
      "diagnostic_contradictions": diagnostic_contradictions,
      "limiting_factors": report.get("limiting_factors", []),
      "recommend_expert_review": bool(
          report.get("recommend_expert_review", True)
      ),
      "reason": report.get("reason"),
  }


def render_detailed_text_report(
    report: Dict[str, Any],
    observation: Optional[Dict[str, Any]] = None,
    kb: Optional[Dict[str, Any]] = None,
) -> str:
  """Формирует структурированный текстовый отчёт без дублирующих разделов."""
  data = build_structured_report(report, observation, kb)
  marker_labels = data.get("marker_labels") or {}
  lines: List[str] = []
  section_num = 1

  status_map = {
      "identified": "Подтверждённый кандидат (в рамках правил KB)",
      "uncertain": "Неопределённый",
      "none": "Недостаточно данных",
  }
  lines.append(
      f"{section_num}. Идентификационный статус: "
      + status_map.get(
          data["identification_status"], data["identification_status"]
      )
  )
  if data["reason"]:
    lines.append(f"   Причина статуса: {data['reason']}")
  section_num += 1

  if data["confirmed_candidate"]:
    c = data["confirmed_candidate"]
    lines.append(
        f"{section_num}. Ведущая гипотеза (подтверждённый кандидат): "
        f"{c['scientific_name']} ({c['variant_name']}, score={c['score']})"
    )
  elif data["leading_hypothesis"]:
    h = data["leading_hypothesis"]
    lines.append(
        f"{section_num}. Ведущая морфологическая гипотеза: "
        f"{h['scientific_name']} ({h['variant_name']}, score={h['score']})"
    )
  else:
    lines.append(f"{section_num}. Ведущая морфологическая гипотеза: не сформирована.")
  section_num += 1

  lines.append(f"{section_num}. Обоснование ведущего кандидата:")
  if observation:
    qc = observation.get("quality") or {}
    cal = bool(observation.get("calibrated_scale", False))
    dims = (
        f"{observation.get('length_um')} × {observation.get('width_um')} мкм"
        if cal
        else "масштаб не откалиброван"
    )
    lines.append(
        f"   Наблюдения: QC(focus={qc.get('is_focused')}, "
        f"light={qc.get('adequate_lighting')}, "
        f"bounds={qc.get('boundaries_visible')}, "
        f"internal={qc.get('internal_structures_readable')}); "
        f"размеры={dims}; форма={observation.get('shape') or 'не указана'}; "
        f"оболочка={observation.get('shell_thickness') or 'не указана'}; "
        f"цвет={observation.get('color') or 'не указан'}."
    )
  for item in data["rationale"] or ["обоснование отсутствует."]:
    lines.append(f"   - {item}")
  section_num += 1

  lines.append(
      f"{section_num}. Значимые альтернативные кандидаты "
      "и дифференциальные компараторы:"
  )
  if data["conflicting_evidence"]:
    lines.append("   Альтернативные кандидаты с конфликтующими признаками:")
    for ev in data["conflicting_evidence"]:
      lines.append(
          f"   - [Конфликт] {ev['scientific_name']} "
          f"({ev['organism_id']}): "
          f"characteristic={ev['confirmed_characteristic_markers']}, "
          f"score={ev['score']}"
      )
  if data["alternatives"]:
    lines.append("   Другие целевые кандидаты HME:")
    for alt in data["alternatives"]:
      reasons = "; ".join(alt.get("reasons_not_confirmed", []))
      lines.append(
          f"   - {alt['scientific_name']} ({alt['organism_id']}, "
          f"score={alt['score']}): {reasons}"
      )
  if not data["conflicting_evidence"] and not data["alternatives"]:
    lines.append(
        "   Другие значимые кандидаты среди целевых организмов HME не выделены."
    )

  if data["comparator_hints"]:
    lines.append("   Дифференциальные компараторы из базы знаний:")
    for comp in data["comparator_hints"]:
      name = comp.get("scientific_name", "Неизвестный компаратор")
      comp_type = comp.get("comparator_type", "тип не указан")
      interpretation = comp.get("interpretation", "")
      size_status = comp.get("size_status")
      size_compatible = comp.get("size_compatible")

      lines.append(f"   - {name} ({comp_type}).")
      if interpretation:
        lines.append(f"     Интерпретация: {interpretation}")
      if size_status is not None:
        lines.append(f"     Размерное соответствие: {size_status}")
      elif size_compatible is not None:
        lines.append(
            "     Размерное соответствие: "
            + ("совместимо" if size_compatible else "не совместимо")
        )
      else:
        lines.append("     Размерное соответствие: не оценивалось.")
  else:
    lines.append(
        "   Дифференциальные компараторы для данной гипотезы "
        "в выходных данных движка отсутствуют."
    )
  section_num += 1

  ms = data["marker_states"]
  lines.append(f"{section_num}. Состояния диагностических признаков:")
  for st_key in ("present", "absent", "unobservable", "not_detected"):
    formatted = [marker_labels.get(m, m) for m in ms[st_key]]
    lines.append(f"   - {st_key}: {', '.join(formatted) or 'нет'}")
  if data["comparator_hints"]:
    lines.append("   Дифференциальные ограничения, связанные с компараторами:")
    for comp in data["comparator_hints"]:
      name = comp.get("scientific_name", "Неизвестный компаратор")
      interpretation = comp.get("interpretation")
      if interpretation:
        lines.append(f"   - {name}: {interpretation}")
  if data["taxonomic_limitations"]:
    lines.append("   Таксономические ограничения идентификации (KB):")
    for t_lim in data["taxonomic_limitations"]:
      lines.append(f"   - {t_lim}")
  section_num += 1

  lines.append(f"{section_num}. Морфологические несоответствия:")
  if data["morphological_mismatches"]:
    for mm in data["morphological_mismatches"]:
      lines.append(f"   - {mm['message']}")
  else:
    lines.append("   - Несоответствий по доступным полям KB не выявлено.")
  section_num += 1

  lines.append(f"{section_num}. Размерные свидетельства и несоответствия:")
  if data["size_mismatches"]:
    for sm in data["size_mismatches"]:
      lines.append(f"   - {sm['message']}")
  if data["size_evidence"]:
    for s in data["size_evidence"]:
      src = ", ".join(s.get("source_ids") or []) or "источник не указан"
      org_prefix = f"организм={s['organism_id']}, " if s.get("organism_id") else ""
      lines.append(
          f"   - Диапазон {s['range_id']} ({org_prefix}{s['range_type']}, "
          f"origin={s['measurement_origin']}, источники={src}): {s['status']}"
      )
  else:
    lines.append("   - Размерные свидетельства недоступны в результате движка.")
  section_num += 1

  lines.append(f"{section_num}. Диагностические противоречия:")
  if data["diagnostic_contradictions"]:
    for c_msg in data["diagnostic_contradictions"]:
      lines.append(f"   - {c_msg}")
  else:
    lines.append("   - Диагностические противоречия не зафиксированы.")
  section_num += 1

  lines.append(f"{section_num}. Итоговые ограничения интерпретации:")
  for lf in data["limiting_factors"] or ["нет"]:
    lines.append(f"   - {lf}")
  lines.append(
      "   Рекомендация: требуется проверка врачом-паразитологом / экспертом."
      if data["recommend_expert_review"]
      else "   Дополнительная проверка не отмечена."
  )
  return "\n".join(lines)
