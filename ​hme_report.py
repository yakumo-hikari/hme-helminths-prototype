from typing import Any, Dict, List, Optional


def build_structured_report(
    report: Dict[str, Any],
    observation: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
  """Собирает структурированный человекочитаемый отчёт из результата движка."""
  id_status = report.get("identification_status") or (
      "identified"
      if report.get("status") == "candidate_identified"
      else ("none" if report.get("identification_level") == "none" else "uncertain")
  )
  primary = report.get("primary_hypothesis")
  leading = report.get("leading_hypothesis") or report.get("morphological_hypothesis")
  anchor = primary or leading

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
          "status": chk.get("status"),
          "matched": chk.get("matched"),
          "reason": chk.get("reason"),
      })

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
      "contradictions": anchor.get("contradictions", []) if anchor else [],
      "limiting_factors": report.get("limiting_factors", []),
      "recommend_expert_review": bool(report.get("recommend_expert_review", True)),
      "reason": report.get("reason"),
  }


def render_detailed_text_report(
    report: Dict[str, Any],
    observation: Optional[Dict[str, Any]] = None,
) -> str:
  """Формирует структурированный текстовый отчёт для кнопки «Подробный отчёт анализа»."""
  data = build_structured_report(report, observation)
  lines: List[str] = []

  status_map = {
      "identified": "Подтверждённый кандидат (в рамках правил KB)",
      "uncertain": "Неопределённый",
      "none": "Недостаточно данных",
  }
  lines.append(f"Идентификационный статус: {status_map.get(data['identification_status'], data['identification_status'])}")
  if data["reason"]:
    lines.append(f"Причина статуса: {data['reason']}")

  if data["confirmed_candidate"]:
    c = data["confirmed_candidate"]
    lines.append(f"Подтверждаемый кандидат: {c['scientific_name']} ({c['variant_name']}, score={c['score']})")
  elif data["leading_hypothesis"]:
    h = data["leading_hypothesis"]
    lines.append(f"Ведущая морфологическая гипотеза: {h['scientific_name']} ({h['variant_name']}, score={h['score']})")
  else:
    lines.append("Ведущая морфологическая гипотеза: не сформирована.")

  if observation:
    qc = observation.get("quality") or {}
    cal = bool(observation.get("calibrated_scale", False))
    dims = (
        f"{observation.get('length_um')}×{observation.get('width_um')} мкм"
        if cal
        else "масштаб не откалиброван"
    )
    lines.append(
        "Наблюдения: "
        f"QC(focus={qc.get('is_focused')}, light={qc.get('adequate_lighting')}, "
        f"bounds={qc.get('boundaries_visible')}, internal={qc.get('internal_structures_readable')}); "
        f"размеры={dims}; форма={observation.get('shape') or 'не указана'}; "
        f"оболочка={observation.get('shell_thickness') or 'не указана'}; "
        f"цвет={observation.get('color') or 'не указан'}."
    )

  if data["rationale"]:
    lines.append("Обоснование ведущей оценки:")
    for item in data["rationale"]:
      lines.append(f"  - {item}")

  if data["conflicting_evidence"]:
    lines.append("Конфликтующие кандидаты:")
    for ev in data["conflicting_evidence"]:
      lines.append(
          f"  - {ev['scientific_name']} ({ev['organism_id']}): "
          f"characteristic={ev['confirmed_characteristic_markers']}, score={ev['score']}"
      )

  if data["alternatives"]:
    lines.append("Рассмотренные альтернативные кандидаты:")
    for alt in data["alternatives"]:
      reasons = "; ".join(alt.get("reasons_not_confirmed", []))
      lines.append(
          f"  - {alt['scientific_name']} ({alt['organism_id']}, score={alt['score']}): {reasons}"
      )

  ms = data["marker_states"]
  lines.append(
      "Состояния маркеров: "
      f"present={ms['present'] or ['нет']}; "
      f"absent={ms['absent'] or ['нет']}; "
      f"unobservable={ms['unobservable'] or ['нет']}; "
      f"not_detected={ms['not_detected'] or ['нет']}."
  )

  if data["size_evidence"]:
    lines.append("Проверки размерных диапазонов:")
    for s in data["size_evidence"]:
      lines.append(
          f"  - {s['range_id']} ({s['range_type']}, origin={s['measurement_origin']}): "
          f"status={s['status']}"
      )

  if data["contradictions"]:
    lines.append("Противоречия:")
    for c_msg in data["contradictions"]:
      lines.append(f"  - {c_msg}")

  lines.append("Ограничения интерпретации:")
  for lf in data["limiting_factors"] or ["нет"]:
    lines.append(f"  - {lf}")

  lines.append(
      "Рекомендация: требуется проверка врачом-паразитологом / экспертом."
      if data["recommend_expert_review"]
      else "Дополнительная проверка не отмечена."
  )
  return "\n".join(lines)
