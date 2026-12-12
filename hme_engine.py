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
  """Сравнение измеренных размеров с каждым источником отдельно."""
  matches = []
  for r in size_ranges:
    l_spec = r.get("length")
    w_spec = r.get("width")

    l_ok = True
    if l_spec and length_um is not None:
      l_min = l_spec.get("min")
      l_max = l_spec.get("max")
      if l_min is not None and length_um < l_min:
        l_ok = False
      if l_max is not None and length_um > l_max:
        l_ok = False

    w_ok = True
    if w_spec and width_um is not None:
      w_min = w_spec.get("min")
      w_max = w_spec.get("max")
      if w_min is not None and width_um < w_min:
        w_ok = False
      if w_max is not None and width_um > w_max:
        w_ok = False

    matches.append({
        "range_id": r["range_id"],
        "range_type": r["range_type"],
        "matched": l_ok and w_ok,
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

  calibrated = observation.get("calibrated_scale", False)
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
      contradictions = []

      var_markers = var.get("markers", [])
      characteristic_markers = [
          m for m in var_markers if m.get("diagnostic_value") == "characteristic"
      ]
      confirmed_characteristic_count = 0

      # 1. Проверка противоречащих маркеров
      for cm in var.get("contradicting_markers", []):
        m_id = cm["marker_id"]
        if obs_markers.get(m_id) == cm["when_state"]:
          contradictions.append(cm["reason"])

      # 2. Проверка диагностических маркеров с учётом 4 состояний
      for m in var_markers:
        m_id = m["marker_id"]
        state = obs_markers.get(m_id, "not_detected")
        weight = {"characteristic": 3.0, "supporting": 1.5}.get(
            m["diagnostic_value"], 1.0
        )

        if state == "present":
          score += weight
          matched_evidence.append(f"Маркер подтверждён: {m['name']} (+{weight})")
          if m.get("diagnostic_value") == "characteristic":
            confirmed_characteristic_count += 1
        elif state == "absent":
          if m["diagnostic_value"] == "characteristic":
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
          else:
            score -= 0.5
        elif state in ("unobservable", "not_detected"):
          unobservable_markers.append(m["name"])

      has_characteristic_requirement = len(characteristic_markers) > 0
      characteristic_confirmed = (
          not has_characteristic_requirement
          or confirmed_characteristic_count > 0
      )

      # 3. Базовые морфологические признаки (форма, толщина оболочки, цвет)
      if obs_shape and obs_shape == var["shape"]["description"]:
        score += 1.0
        matched_evidence.append(f"Форма совпадает: {obs_shape}")
      if obs_shell_thickness and obs_shell_thickness == var["shell"].get(
          "thickness"
      ):
        score += 1.0
        matched_evidence.append(f"Толщина оболочки совпадает: {obs_shell_thickness}")
      if obs_color and obs_color == var["color"].get("description"):
        score += 0.5
        matched_evidence.append(f"Цвет совпадает: {obs_color}")

      # 4. Размеры (только при наличии калибровки, без смешивания источников)
      size_checks = []
      if calibrated and (length_um is not None or width_um is not None):
        size_checks = match_size_ranges(
            length_um, width_um, var.get("size_ranges_um", [])
        )
        if any(s["matched"] for s in size_checks):
          score += 2.0
          matched_evidence.append(
              "Размеры укладываются в эталонный диапазон источника"
          )
        else:
          contradictions.append(
              "Измеренные размеры выходят за пределы эталонных диапазонов"
              " варианта"
          )
          score -= 1.5

      candidates.append({
          "organism_id": org["organism_id"],
          "scientific_name": org["scientific_name"],
          "variant_id": var["variant_id"],
          "variant_name": var["name"],
          "score": round(score, 2),
          "matched_evidence": matched_evidence,
          "unobservable_markers": unobservable_markers,
          "contradictions": contradictions,
          "size_checks": size_checks,
          "characteristic_confirmed": characteristic_confirmed,
          "references": org.get("references", []),
      })

  candidates.sort(key=lambda x: x["score"], reverse=True)
  top = candidates[0]
  second = candidates[1] if len(candidates) > 1 else None

  # Модуль 4: верификация и запрет принудительного выбора
  if not top["characteristic_confirmed"]:
    limiting_factors.append(
        "Не подтверждён ни один характерный (characteristic) маркер"
        " ведущего кандидата."
    )
  if top["score"] < 3.0:
    limiting_factors.append(
        "Недостаточно подтверждённых диагностических признаков."
    )
  if top["contradictions"]:
    limiting_factors.extend(top["contradictions"])
  if top["unobservable_markers"]:
    limiting_factors.append(
        "Не наблюдались / не определены признаки: "
        + ", ".join(top["unobservable_markers"])
    )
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
