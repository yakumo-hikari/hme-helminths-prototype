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
        measured_value = length_um if length_um is not None else width_um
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


def _build_llm_payload(
    status: str,
    candidate: Dict[str, Any],
    variant_status: str,
    conflicting_organisms: List[str],
    limiting_factors: List[str],
) -> Dict[str, Any]:
  """Структурированный payload для Neuro-Judge / LLM без права переоценки."""
  size_evidence = [
      {
          "range_id": s["range_id"],
          "range_type": s["range_type"],
          "matched": s["matched"],
          "evidence": s["evidence"],
      }
      for s in candidate.get("size_checks", [])
      if s.get("matched")
  ]
  return {
      "status": status,
      "variant_status": variant_status,
      "organism_id": candidate["organism_id"],
      "variant_id": candidate["variant_id"],
      "confirmed_characteristic_markers": candidate[
          "confirmed_characteristic_markers"
      ],
      "confirmed_supporting_markers": candidate[
          "confirmed_supporting_markers"
      ],
      "absent_markers": candidate["absent_markers"],
      "unobservable_markers": candidate["unobservable_markers"],
      "not_detected_markers": candidate["not_detected_markers"],
      "contradictions": candidate["contradictions"],
      "size_evidence": size_evidence,
      "conflicting_organisms": conflicting_organisms,
      "limiting_factors": limiting_factors,
      "score": candidate["score"],
      "grounding_rules": {
          "allow_new_markers": False,
          "allow_status_override": False,
          "allow_confidence_upgrade": False,
      },
  }


def evaluate_observation(
    kb: Dict[str, Any], observation: Dict[str, Any]
) -> Dict[str, Any]:
  """Модули 1–4: контроль качества, приоритет characteristic и верификация."""
  qc_result = check_image_quality(observation.get("quality", {}))
  if not qc_result["passed"]:
    return {
        "status": "uncertain",
        "label": kb["uncertainty_and_abstention_policy"]["uncertain_label"],
        "reason": "Снимок не прошёл контроль качества (Модуль 1).",
        "limiting_factors": qc_result["reasons"],
        "recommend_expert_review": True,
        "candidates": [],
        "llm_payload": None,
    }

  calibrated = bool(observation.get("calibrated_scale", False))
  length_um = observation.get("length_um") if calibrated else None
  width_um = observation.get("width_um") if calibrated else None
  obs_markers = observation.get("markers", {})
  obs_shape = observation.get("shape")
  obs_shell_thickness = observation.get("shell_thickness")
  obs_color = observation.get("color")

  base_limiting_factors = []
  if not calibrated:
    base_limiting_factors.append(
        "Отсутствует откалиброванный масштаб (мкм/px): сравнение размеров"
        " отключено."
    )

  candidates: List[Dict[str, Any]] = []
  confirmed_char_by_org: Dict[str, List[str]] = {}
  confirmed_char_variants_by_org: Dict[str, List[str]] = {}

  for org in kb["organisms"]:
    org_id = org["organism_id"]
    for var in org["variants"]:
      score = 0.0
      matched_evidence = []
      confirmed_characteristic_markers = []
      confirmed_supporting_markers = []
      absent_markers = []
      unobservable_markers = []
      not_detected_markers = []
      contradictions = []
      size_warnings = []

      var_markers = var.get("markers", [])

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
            confirmed_characteristic_markers.append(m_id)
            confirmed_char_by_org.setdefault(org_id, []).append(m_id)
            confirmed_char_variants_by_org.setdefault(org_id, []).append(
                var["variant_id"]
            )
          elif diag_val == "supporting":
            confirmed_supporting_markers.append(m_id)
        elif state == "absent":
          absent_markers.append(m_id)
          if diag_val == "characteristic":
            contradictions.append(
                f"Отсутствует характерный признак: {m['name']}"
            )
            score -= weight
          elif diag_val == "supporting":
            if m_id == "M_MAMMILLATED_COAT" and org_id == "ASC_001":
              matched_evidence.append(
                  "Бугристая оболочка отсутствует — возможна декортикация"
                  " (MOD_DECORTICATION)"
              )
            else:
              score -= 0.5
        elif state == "unobservable":
          unobservable_markers.append(m["name"])
        else:
          not_detected_markers.append(m["name"])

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

      # 4. Размеры (дополнительное свидетельство при откалиброванном масштабе)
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
          "organism_id": org_id,
          "scientific_name": org["scientific_name"],
          "variant_id": var["variant_id"],
          "variant_name": var["name"],
          "score": round(score, 2),
          "matched_evidence": matched_evidence,
          "confirmed_characteristic_markers": confirmed_characteristic_markers,
          "confirmed_supporting_markers": confirmed_supporting_markers,
          "absent_markers": absent_markers,
          "unobservable_markers": unobservable_markers,
          "not_detected_markers": not_detected_markers,
          "contradictions": contradictions,
          "size_warnings": size_warnings,
          "size_checks": size_checks,
          "characteristic_confirmed": len(confirmed_characteristic_markers) > 0,
          "references": org.get("references", []),
      })

  candidates.sort(key=lambda x: x["score"], reverse=True)

  best_by_organism: Dict[str, Dict[str, Any]] = {}
  for candidate in candidates:
    org_id = candidate["organism_id"]
    if org_id not in best_by_organism:
      best_by_organism[org_id] = candidate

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
        "llm_payload": None,
    }

  # Шаг 1 приоритетной логики: конфликт characteristic между организмами
  conflicting_organisms = sorted(confirmed_char_by_org.keys())
  if len(conflicting_organisms) > 1:
    top_conflicting = max(
        (
            c
            for c in organism_candidates
            if c["organism_id"] in conflicting_organisms
        ),
        key=lambda x: x["score"],
    )
    limiting_factors = list(base_limiting_factors)
    limiting_factors.append(
        "Конфликт характерных признаков разных организмов: "
        + ", ".join(conflicting_organisms)
    )
    limiting_factors.extend(top_conflicting["contradictions"])
    limiting_factors.extend(top_conflicting["size_warnings"])
    return {
        "status": "uncertain",
        "label": kb["uncertainty_and_abstention_policy"]["uncertain_label"],
        "reason": "Подтверждены характерные признаки разных организмов.",
        "conflicting_organisms": conflicting_organisms,
        "leading_hypothesis": top_conflicting,
        "limiting_factors": limiting_factors,
        "recommend_expert_review": True,
        "candidates": candidates,
        "llm_payload": _build_llm_payload(
            status="uncertain",
            candidate=top_conflicting,
            variant_status="indeterminate",
            conflicting_organisms=conflicting_organisms,
            limiting_factors=limiting_factors,
        ),
    }

  # Шаг 2: ни один characteristic не подтверждён
  if len(conflicting_organisms) == 0:
    top = organism_candidates[0]
    limiting_factors = list(base_limiting_factors)
    limiting_factors.append(
        "Не подтверждён ни один характерный (characteristic) маркер."
    )
    limiting_factors.extend(top["contradictions"])
    limiting_factors.extend(top["size_warnings"])
    return {
        "status": "uncertain",
        "label": kb["uncertainty_and_abstention_policy"]["uncertain_label"],
        "reason": "Отсутствуют подтверждённые характерные признаки.",
        "leading_hypothesis": top,
        "limiting_factors": limiting_factors,
        "recommend_expert_review": True,
        "candidates": candidates,
        "llm_payload": _build_llm_payload(
            status="uncertain",
            candidate=top,
            variant_status="indeterminate",
            conflicting_organisms=[],
            limiting_factors=limiting_factors,
        ),
    }

  # Шаг 3: один организм с подтверждённым characteristic-маркером
  target_org_id = conflicting_organisms[0]
  org_vars = [c for c in candidates if c["organism_id"] == target_org_id]
  # Предпочитаем вариант с подтверждённым characteristic, далее по score
  org_vars.sort(
      key=lambda x: (x["characteristic_confirmed"], x["score"]),
      reverse=True,
  )
  selected = org_vars[0]

  distinct_char_variants = set(
      confirmed_char_variants_by_org.get(target_org_id, [])
  )
  variant_status = (
      "ambiguous" if len(distinct_char_variants) > 1 else "resolved"
  )

  limiting_factors = list(base_limiting_factors)
  if variant_status == "ambiguous":
    limiting_factors.append(
        "Характерные признаки подтверждают несколько вариантов одного вида: "
        + ", ".join(sorted(distinct_char_variants))
    )
  if selected["contradictions"]:
    limiting_factors.extend(selected["contradictions"])
  if selected["size_warnings"]:
    limiting_factors.extend(selected["size_warnings"])

  if selected["contradictions"]:
    return {
        "status": "uncertain",
        "label": kb["uncertainty_and_abstention_policy"]["uncertain_label"],
        "reason": "Обнаружены противоречия у кандидата с характерным признаком.",
        "variant_status": variant_status,
        "leading_hypothesis": selected,
        "limiting_factors": limiting_factors,
        "recommend_expert_review": True,
        "candidates": candidates,
        "llm_payload": _build_llm_payload(
            status="uncertain",
            candidate=selected,
            variant_status=variant_status,
            conflicting_organisms=[],
            limiting_factors=limiting_factors,
        ),
    }

  return {
      "status": "candidate_identified",
      "variant_status": variant_status,
      "primary_hypothesis": selected,
      "limiting_factors": limiting_factors,
      "recommend_expert_review": True,
      "candidates": candidates,
      "llm_payload": _build_llm_payload(
          status="candidate_identified",
          candidate=selected,
          variant_status=variant_status,
          conflicting_organisms=[],
          limiting_factors=limiting_factors,
      ),
  }
