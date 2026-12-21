import json
from pathlib import Path
from typing import Any, Dict, List, Optional


def load_kb(path: str = "helminths_kb_v1.3.json") -> Dict[str, Any]:
  with Path(path).open("r", encoding="utf-8") as f:
    return json.load(f)


def check_image_quality(qc: Dict[str, Any]) -> Dict[str, Any]:
  """Модуль 1: проверка технической пригодности снимка."""
  reasons = []
  if not qc.get("is_focused", False):
    reasons.append("Низкая резкость / отсутствие фокуса.")
  if not qc.get("adequate_lighting", False):
    reasons.append("Недостаточное или неравномерное освещение/контраст.")
  if not qc.get("boundaries_visible", False):
    reasons.append("Границы объекта нечёткие или перекрыты.")
  if not qc.get("internal_structures_readable", False):
    reasons.append("Внутренние морфологические структуры неразличимы.")

  return {
      "passed": len(reasons) == 0,
      "reasons": reasons,
  }


def match_size_ranges(
    length_um: Optional[float],
    width_um: Optional[float],
    size_ranges: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
  """Сравнение измерений с диапазонами каждого источника отдельно."""
  matches = []
  measurements = {
      "length": length_um,
      "width": width_um,
  }

  for r in size_ranges:
    dimensions_checked = 0
    dimensions_complete = True
    dimensions_within_range = True

    has_axis_spec = False
    for dimension in ("length", "width"):
      spec = r.get(dimension)
      if not isinstance(spec, dict):
        continue

      min_value = spec.get("min")
      max_value = spec.get("max")
      if min_value is None and max_value is None:
        continue

      has_axis_spec = True
      measured_value = measurements[dimension]
      if measured_value is None:
        dimensions_complete = False
        continue

      dimensions_checked += 1
      if min_value is not None and measured_value < min_value:
        dimensions_within_range = False
      if max_value is not None and measured_value > max_value:
        dimensions_within_range = False

    overall_spec = r.get("overall_size")
    if not has_axis_spec and isinstance(overall_spec, dict):
      min_value = overall_spec.get("min")
      max_value = overall_spec.get("max")
      if min_value is not None or max_value is not None:
        measured_value = (
            length_um if length_um is not None else width_um
        )
        if measured_value is None:
          dimensions_complete = False
        else:
          dimensions_checked += 1
          if min_value is not None and measured_value < min_value:
            dimensions_within_range = False
          if max_value is not None and measured_value > max_value:
            dimensions_within_range = False

    matched = (
        dimensions_checked > 0
        and dimensions_complete
        and dimensions_within_range
    )

    matches.append({
        "range_id": r["range_id"],
        "range_type": r["range_type"],
        "matched": matched,
        "evidence": r.get("evidence", []),
    })

  return matches


def evaluate_observation(
    kb: Dict[str, Any], observation: Dict[str, Any]
) -> Dict[str, Any]:
  """Модули 1–4: контроль качества, сопоставление с базой и верификация."""
  qc_result = check_image_quality(observation.get("quality", {}))
  if not qc_result["passed"]:
    return {
        "status": "uncertain",
        "label": kb["uncertainty_and_abstention_policy"]["uncertain_label"],
        "reason": "Снимок не прошёл контроль качества (Модуль 1).",
        "limiting_factors": qc_result["reasons"],
        "recommend_expert_review": True,
        "candidates": [],
    }

  calibrated = bool(observation.get("calibrated_scale", False))
  length_um = observation.get("length_um") if calibrated else None
  width_um = observation.get("width_um") if calibrated else None
  obs_markers = observation.get("markers", {})
  obs_shape = observation.get("shape")
  obs_shell_thickness = observation.get("shell_thickness")
  obs_color = observation.get("color")

  limiting_factors = []
  if not calibrated:
    limiting_factors.append(
        "Отсутствует откалиброванный масштаб (мкм/px): сравнение размеров"
        " отключено."
    )

  candidates = []

  for org in kb["organisms"]:
    for var in org["variants"]:
      score = 0.0
      matched_evidence = []
      unobservable_markers = []
      not_detected_markers = []
      contradictions = []
      size_warnings = []

      var_markers = var.get("markers", [])
      characteristic_markers = [
          m for m in var_markers if m.get("diagnostic_value") == "characteristic"
      ]
      confirmed_characteristic_count = 0

      # 1. Явно противоречащие маркеры из KB
      for cm in var.get("contradicting_markers", []):
        m_id = cm["marker_id"]
        if obs_markers.get(m_id) == cm["when_state"]:
          contradictions.append(cm["reason"])

      # 2. Диагностические маркеры
      for m in var_markers:
        m_id = m["marker_id"]
        state = obs_markers.get(m_id, "not_detected")
        diag_val = m.get("diagnostic_value", "contextual")
        weight = {"characteristic": 3.0, "supporting": 1.5}.get(diag_val, 0.0)

        if state == "present":
          score += weight
          matched_evidence.append(f"Маркер подтверждён: {m['name']} (+{weight})")
          if diag_val == "characteristic":
            confirmed_characteristic_count += 1
        elif state == "absent":
          if diag_val == "characteristic":
            contradictions.append(
                f"Отсутствует характерный признак: {m['name']}"
            )
            score -= weight
          elif (
              m_id == "M_MAMMILLATED_COAT"
              and org["organism_id"] == "ASC_001"
          ):
            matched_evidence.append(
                "Бугристая оболочка отсутствует — возможна декортикация"
                " (MOD_DECORTICATION)"
            )
        elif state == "unobservable":
          unobservable_markers.append(m["name"])
        else:
          not_detected_markers.append(m["name"])

      has_characteristic_requirement = len(characteristic_markers) > 0
      characteristic_confirmed = (
          not has_characteristic_requirement
          or confirmed_characteristic_count > 0
      )

      # 3. Базовые морфологические признаки
      if obs_shape and obs_shape == var["shape"].get("description"):
        score += 1.0
        matched_evidence.append(f"Форма совпадает: {obs_shape}")
      if obs_shell_thickness and obs_shell_thickness == var["shell"].get(
          "thickness"
      ):
        score += 1.0
        matched_evidence.append(
            f"Толщина оболочки совпадает: {obs_shell_thickness}"
        )
      if obs_color and obs_color == var["color"].get("description"):
        score += 0.5
        matched_evidence.append(f"Цвет совпадает: {obs_color}")

      # 4. Размеры (только при откалиброванном масштабе)
      size_checks = []
      if calibrated and (length_um is not None or width_um is not None):
        size_checks = match_size_ranges(
            length_um, width_um, var.get("size_ranges_um", [])
        )
        if size_checks:
          if any(s["matched"] for s in size_checks):
            score += 2.0
            matched_evidence.append(
                "Размеры укладываются в эталонный диапазон источника"
            )
          else:
            score -= 1.5
            size_warnings.append(
                "Измеренные размеры не совпали с доступными эталонными"
                " диапазонами."
            )

      candidates.append({
          "organism_id": org["organism_id"],
          "scientific_name": org["scientific_name"],
          "variant_id": var["variant_id"],
          "variant_name": var["name"],
          "score": round(score, 2),
          "matched_evidence": matched_evidence,
          "unobservable_markers": unobservable_markers,
          "not_detected_markers": not_detected_markers,
          "contradictions": contradictions,
          "size_warnings": size_warnings,
          "size_checks": size_checks,
          "characteristic_confirmed": characteristic_confirmed,
          "references": org.get("references", []),
      })

  candidates.sort(key=lambda x: x["score"], reverse=True)

  best_by_organism: Dict[str, Dict[str, Any]] = {}
  for candidate in candidates:
    organism_id = candidate["organism_id"]
    if organism_id not in best_by_organism:
      best_by_organism[organism_id] = candidate

  organism_candidates = sorted(
      best_by_organism.values(),
      key=lambda x: x["score"],
      reverse=True,
  )

  if not organism_candidates:
    return {
        "status": "uncertain",
        "label": kb["uncertainty_and_abstention_policy"]["uncertain_label"],
        "reason": "В базе знаний отсутствуют доступные варианты для сравнения.",
        "limiting_factors": ["Нет кандидатов для оценки."],
        "recommend_expert_review": True,
        "candidates": [],
    }

  top = organism_candidates[0]
  second = organism_candidates[1] if len(organism_candidates) > 1 else None

  if not top["characteristic_confirmed"]:
    limiting_factors.append(
        "Не подтверждён ни один характерный (characteristic) маркер"
        " ведущего кандидата."
    )
  if top["score"] < 3.5:
    limiting_factors.append(
        "Недостаточно подтверждённых диагностических признаков."
    )
  if top["contradictions"]:
    limiting_factors.extend(top["contradictions"])
  if top.get("size_warnings"):
    limiting_factors.extend(top["size_warnings"])
  if second and (top["score"] - second["score"]) < 1.5 and second["score"] > 0:
    limiting_factors.append(
        f"Близкий конкурирующий кандидат: {second['scientific_name']}"
        f" ({second['variant_name']})."
    )

  is_confident = (
      top["characteristic_confirmed"]
      and top["score"] >= 3.5
      and len(top["contradictions"]) == 0
      and (not second or (top["score"] - second["score"]) >= 1.5)
  )

  if not is_confident:
    return {
        "status": "uncertain",
        "label": kb["uncertainty_and_abstention_policy"]["uncertain_label"],
        "leading_hypothesis": top,
        "limiting_factors": limiting_factors,
        "recommend_expert_review": True,
        "candidates": candidates,
    }

  return {
      "status": "candidate_identified",
      "primary_hypothesis": top,
      "limiting_factors": limiting_factors,
      "recommend_expert_review": True,
      "candidates": candidates,
  }
