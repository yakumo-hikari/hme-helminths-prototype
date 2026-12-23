from typing import Any, Dict, List, Optional


def _find_variant_spec(
    kb: Optional[Dict[str, Any]],
    organism_id: Optional[str],
    variant_id: Optional[str],
) -> Dict[str, Any]:
  if not kb or not organism_id:
    return {}
  for org in kb.get("organisms", []):
    if org.get("organism_id") != organism_id:
      continue
    variants = org.get("variants", [])
    if variant_id:
      for var in variants:
        if var.get("variant_id") == variant_id:
          return var
    return variants[0] if variants else {}
  return {}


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
  leading = report.get("leading_hypothesis") or report.get(
      "morphological_hypothesis"
  )
  anchor = primary or leading

  variant_spec = _find_variant_spec(
      kb,
      anchor.get("organism_id") if anchor else None,
      anchor.get("variant_id") if anchor else None,
  )
  candidate_name = anchor.get("scientific_name", "кандидата") if anchor else ""

  obs_markers = (observation or {}).get("markers") or {}
  marker_states = {
      "present": [k for k, v in obs_markers.items() if v == "present"],
      "absent": [k for k, v in obs_markers.items() if v == "absent"],
      "unobservable": [k for k, v in obs_markers.items() if v == "unobservable"],
      "not_detected": [k for k, v in obs_markers.items() if v == "not_detected"],
  }

  size_evidence: List[Dict[str, Any]] = []
  if anchor:
    for chk in anchor.get("size_checks", []):
      size_evidence.append({
          "range_id": chk.get("range_id"),
          "range_type": chk.get("range_type"),
          "measurement_origin": chk.get("measurement_origin", "unspecified"),
          "source_ids": chk.get("source_ids", []),
          "status": chk.get("status"),
          "matched": chk.get("matched"),
          "reason": chk.get("reason"),
      })

  morphological_mismatches = _compute_morphological_mismatches(
      observation, variant_spec, candidate_name
  )
  size_mismatches = _build_size_mismatches(
      observation, anchor, variant_spec, candidate_name
  )

  rationale: List[str] = []
  if anchor:
    if anchor.get("confirmed_characteristic_markers"):
      rationale.append(
          "Подтверждены характерные маркеры: "
          + ", ".join(anchor["confirmed_characteristic_markers"])
          + "."
      )
    else:
      rationale.append(
          "Характерный маркер не подтверждён; оценка носит гипотетический характер."
      )
    rationale.extend(anchor.get("matched_evidence", []))

  return {
      "identification_status": id_status,
      "confirmed_candidate": primary,
      "leading_hypothesis": leading,
      "rationale": rationale,
      "alternatives": report.get("alternative_candidates", []),
      "conflicting_evidence": report.get("conflicting_evidence", []),
      "marker_states": marker_states,
      "size_evidence": size_evidence,
      "morphological_mismatches": morphological_mismatches,
      "size_mismatches": size_mismatches,
      "diagnostic_contradictions": (
          anchor.get("contradictions", []) if anchor else []
      ),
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

  lines.append(f"{section_num}. Значимые альтернативные кандидаты:")
  if data["conflicting_evidence"]:
    for ev in data["conflicting_evidence"]:
      lines.append(
          f"   - [Конфликт] {ev['scientific_name']} ({ev['organism_id']}): "
          f"characteristic={ev['confirmed_characteristic_markers']}, score={ev['score']}"
      )
  if data["alternatives"]:
    for alt in data["alternatives"]:
      reasons = "; ".join(alt.get("reasons_not_confirmed", []))
      lines.append(
          f"   - {alt['scientific_name']} ({alt['organism_id']}, "
          f"score={alt['score']}): {reasons}"
      )
  if not data["conflicting_evidence"] and not data["alternatives"]:
    lines.append("   - Значимые альтернативные кандидаты не выделены.")
  section_num += 1

  ms = data["marker_states"]
  lines.append(f"{section_num}. Состояния диагностических признаков:")
  lines.append(f"   - present: {', '.join(ms['present']) or 'нет'}")
  lines.append(f"   - absent: {', '.join(ms['absent']) or 'нет'}")
  lines.append(f"   - unobservable: {', '.join(ms['unobservable']) or 'нет'}")
  lines.append(f"   - not_detected: {', '.join(ms['not_detected']) or 'нет'}")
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
      lines.append(
          f"   - Диапазон {s['range_id']} ({s['range_type']}, "
          f"origin={s['measurement_origin']}, источники={src}): {s['status']}"
      )
  else:
    lines.append("   - Размерные диапазоны не оценивались.")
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
