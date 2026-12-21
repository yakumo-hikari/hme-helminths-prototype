import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


SUPPORTED_SCHEMA_VERSIONS = {"1.3"}
DEFAULT_ALLOWED_STATES = ("present", "absent", "unobservable", "not_detected")
SCORE_WEIGHTS = {
    "characteristic": 3.0,
    "supporting": 1.5,
    "contextual": 0.0,
}
SUPPORTING_ABSENT_PENALTY = -0.5
SIZE_MATCH_BONUS = 2.0
SIZE_MISMATCH_PENALTY = -1.5


class KnowledgeBaseError(ValueError):
  """Ошибка структуры, версии или целостности базы знаний HME."""


def validate_kb(kb: Dict[str, Any]) -> List[str]:
  """Проверяет схему, версию, таксономические правила и ссылки в KB."""
  if not isinstance(kb, dict):
    raise KnowledgeBaseError("База знаний должна быть JSON-объектом.")

  version = str(kb.get("schema_version", "")).strip()
  if version not in SUPPORTED_SCHEMA_VERSIONS:
    raise KnowledgeBaseError(
        f"Неподдерживаемая версия схемы KB: '{version}'."
    )

  organisms = kb.get("organisms")
  if not isinstance(organisms, list) or not organisms:
    raise KnowledgeBaseError("В базе знаний отсутствует непустой список organisms[].")

  taxonomy_rules = kb.get("taxonomy_rules") or {}
  allowed_ids = taxonomy_rules.get("allowed_organism_ids")
  target_only = bool(taxonomy_rules.get("target_organisms_only", False))

  source_registry = kb.get("source_registry") or {}
  diff_comps = (kb.get("differential_comparisons") or {}).get("comparators") or []
  comparator_ids = {
      c.get("comparator_id") for c in diff_comps if isinstance(c, dict) and c.get("comparator_id")
  }

  warnings: List[str] = []
  seen_org_ids = set()
  seen_variant_ids = set()
  seen_marker_ids = set()

  for org in organisms:
    org_id = org.get("organism_id")
    if not org_id:
      raise KnowledgeBaseError("Обнаружен организм без organism_id.")
    if org_id in seen_org_ids:
      raise KnowledgeBaseError(f"Дублирующийся organism_id: '{org_id}'.")
    seen_org_ids.add(org_id)

    if target_only and isinstance(allowed_ids, list) and org_id not in allowed_ids:
      raise KnowledgeBaseError(
          f"Организм '{org_id}' не входит в taxonomy_rules.allowed_organism_ids."
      )

    for ref in org.get("references", []):
      if ref not in source_registry:
        warnings.append(f"Источник '{ref}' у {org_id} не найден в source_registry.")

    for comp_ref in org.get("differential_comparator_refs", []):
      if comp_ref not in comparator_ids:
        warnings.append(
            f"Компаратор '{comp_ref}' у {org_id} не найден в differential_comparisons.comparators."
        )

    mod_ids = set()
    for mod in org.get("shell_coat_modifications", []):
      mod_id = mod.get("modification_id")
      if mod_id:
        mod_ids.add(mod_id)
      for ref in mod.get("evidence", []):
        if ref not in source_registry:
          warnings.append(
              f"Источник '{ref}' модификации '{mod_id}' отсутствует в source_registry."
          )

    variants = org.get("variants", [])
    if not variants:
      raise KnowledgeBaseError(f"У организма '{org_id}' нет вариантов.")

    for var in variants:
      var_id = var.get("variant_id")
      if not var_id:
        raise KnowledgeBaseError(f"Вариант у '{org_id}' не имеет variant_id.")
      if var_id in seen_variant_ids:
        raise KnowledgeBaseError(f"Дублирующийся variant_id: '{var_id}'.")
      seen_variant_ids.add(var_id)

      var_marker_ids = set()
      for m in var.get("markers", []):
        m_id = m.get("marker_id")
        if not m_id:
          raise KnowledgeBaseError(f"Маркер в '{var_id}' не имеет marker_id.")
        if m_id in seen_marker_ids and m_id not in var_marker_ids:
          warnings.append(
              f"Маркер '{m_id}' повторно используется вне варианта '{var_id}'."
          )
        var_marker_ids.add(m_id)
        seen_marker_ids.add(m_id)

        for mod_ref in m.get("modifiable_by", []):
          if mod_ref not in mod_ids:
            warnings.append(
                f"Модификация '{mod_ref}' у маркера '{m_id}' не описана в {org_id}."
            )

        states = m.get("allowed_states")
        if not states or not set(states).issubset(set(DEFAULT_ALLOWED_STATES)):
          raise KnowledgeBaseError(
              f"Некорректные allowed_states у маркера '{m_id}'."
          )

  return warnings


def load_kb(path: str = "helminths_kb_v1.3.json") -> Dict[str, Any]:
  kb_path = Path(path)
  if not kb_path.exists():
    raise KnowledgeBaseError(f"Файл базы знаний не найден: {kb_path}")
  try:
    with kb_path.open("r", encoding="utf-8") as f:
      data = json.load(f)
  except json.JSONDecodeError as exc:
    raise KnowledgeBaseError(f"Ошибка разбора JSON базы знаний: {exc}") from exc
  validate_kb(data)
  return data


def get_kb_marker_catalog(kb: Dict[str, Any]) -> List[Dict[str, str]]:
  """Возвращает упорядоченный каталог маркеров из KB без дублирования ID."""
  catalog: List[Dict[str, str]] = []
  seen = set()
  for org in kb.get("organisms", []):
    for var in org.get("variants", []):
      for m in var.get("markers", []):
        m_id = m.get("marker_id")
        if not m_id or m_id in seen:
          continue
        seen.add(m_id)
        catalog.append({
            "marker_id": m_id,
            "name": m.get("name", m_id),
            "label_ru": m.get("label_ru") or f"{m.get('name', m_id)} ({m_id})",
            "diagnostic_value": m.get("diagnostic_value", "contextual"),
        })
  return catalog


def check_image_quality(
    qc: Dict[str, Any],
    *,
    require_internal_structures: bool = True,
) -> Dict[str, Any]:
  """Модуль 1: проверка технической пригодности снимка."""
  reasons: List[str] = []
  if not bool(qc.get("is_focused", False)):
    reasons.append("Низкая резкость / отсутствие фокуса.")
  if not bool(qc.get("adequate_lighting", False)):
    reasons.append("Недостаточное или неравномерное освещение/контраст.")
  if not bool(qc.get("boundaries_visible", False)):
    reasons.append("Границы объекта нечёткие или перекрыты.")
  if require_internal_structures and not bool(
      qc.get("internal_structures_readable", False)
  ):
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
  """Сравнивает размеры с каждым диапазоном отдельно.

  Не сравнивает overall_size с осями length/width: при отсутствии
  соответствующих измерений возвращает status='not_evaluable'.
  """
  matches: List[Dict[str, Any]] = []
  measurements = {"length": length_um, "width": width_um}

  for r in size_ranges:
    range_id = r.get("range_id", "unknown_range")
    range_type = r.get("range_type", "unspecified")
    evidence = r.get("evidence", [])
    source_ids = r.get("source_ids", evidence)

    overall_spec = r.get("overall_size")
    has_length = isinstance(r.get("length"), dict) and (
        r["length"].get("min") is not None or r["length"].get("max") is not None
    )
    has_width = isinstance(r.get("width"), dict) and (
        r["width"].get("min") is not None or r["width"].get("max") is not None
    )

    if not has_length and not has_width and isinstance(overall_spec, dict):
      matches.append({
          "range_id": range_id,
          "range_type": range_type,
          "source_ids": source_ids,
          "status": "not_evaluable",
          "matched": False,
          "reason": "overall_size без указания осей не сопоставляется с длиной/шириной.",
          "evidence": evidence,
      })
      continue

    checked_axes = 0
    missing_axes = 0
    within_all_checked = True

    for axis in ("length", "width"):
      spec = r.get(axis)
      if not isinstance(spec, dict):
        continue
      min_val = spec.get("min")
      max_val = spec.get("max")
      if min_val is None and max_val is None:
        continue

      measured = measurements[axis]
      if measured is None:
        missing_axes += 1
        continue

      checked_axes += 1
      if min_val is not None and measured < min_val:
        within_all_checked = False
      if max_val is not None and measured > max_val:
        within_all_checked = False

    if checked_axes == 0 or missing_axes > 0:
      matches.append({
          "range_id": range_id,
          "range_type": range_type,
          "source_ids": source_ids,
          "status": "not_evaluable",
          "matched": False,
          "reason": "Недостаточно измерений по осям диапазона.",
          "evidence": evidence,
      })
    else:
      matches.append({
          "range_id": range_id,
          "range_type": range_type,
          "source_ids": source_ids,
          "status": "matched" if within_all_checked else "outside_range",
          "matched": within_all_checked,
          "reason": None,
          "evidence": evidence,
      })

  return matches


def _collect_comparator_hints(
    kb: Dict[str, Any],
    org_id: str,
    length_um: Optional[float],
    width_um: Optional[float],
    calibrated: bool,
) -> List[Dict[str, Any]]:
  """Формирует справочные подсказки о компараторах без ложной идентификации."""
  hints: List[Dict[str, Any]] = []
  diff_comps = (kb.get("differential_comparisons") or {}).get("comparators") or []
  for comp in diff_comps:
    if comp.get("compared_against_organism_id") != org_id:
      continue
    size_match = None
    if calibrated and (length_um is not None or width_um is not None):
      checks = match_size_ranges(
          length_um, width_um, comp.get("size_ranges_um", [])
      )
      if checks:
        size_match = any(c["matched"] for c in checks)
    hints.append({
        "comparator_id": comp.get("comparator_id"),
        "scientific_name": comp.get("scientific_name"),
        "comparator_type": comp.get("comparator_type"),
        "size_compatible": size_match,
        "interpretation": comp.get("interpretation", ""),
        "evidence": comp.get("evidence", []),
    })
  return hints


def _build_llm_payload(
    *,
    status: str,
    identification_level: str,
    variant_status: str,
    candidate: Optional[Dict[str, Any]],
    conflicting_organisms: List[str],
    limiting_factors: List[str],
    modifications_detected: List[Dict[str, Any]],
    comparator_hints: List[Dict[str, Any]],
) -> Dict[str, Any]:
  """Структурированный payload для Neuro-Judge / LLM без права переоценки."""
  if candidate is None:
    return {
        "status": status,
        "identification_level": identification_level,
        "variant_status": variant_status,
        "organism_id": None,
        "variant_id": None,
        "confirmed_characteristic_markers": [],
        "confirmed_supporting_markers": [],
        "absent_markers": [],
        "unobservable_markers": [],
        "not_detected_markers": [],
        "contradictions": [],
        "size_evidence": [],
        "modifications_detected": modifications_detected,
        "comparator_hints": comparator_hints,
        "conflicting_organisms": conflicting_organisms,
        "limiting_factors": limiting_factors,
        "score": None,
        "grounding_rules": {
            "allow_new_markers": False,
            "allow_status_override": False,
            "allow_confidence_upgrade": False,
        },
    }

  size_evidence = [
      {
          "range_id": s["range_id"],
          "range_type": s["range_type"],
          "status": s["status"],
          "matched": s["matched"],
          "evidence": s["evidence"],
      }
      for s in candidate.get("size_checks", [])
      if s.get("status") != "not_evaluable"
  ]

  return {
      "status": status,
      "identification_level": identification_level,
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
      "modifications_detected": modifications_detected,
      "comparator_hints": comparator_hints,
      "conflicting_organisms": conflicting_organisms,
      "limiting_factors": limiting_factors,
      "score": candidate["score"],
      "grounding_rules": {
          "allow_new_markers": False,
          "allow_status_override": False,
          "allow_confidence_upgrade": False,
      },
  }


def _unified_result(
    *,
    status: str,
    label: Optional[str],
    reason: Optional[str],
    identification_level: str,
    primary_hypothesis: Optional[Dict[str, Any]],
    leading_hypothesis: Optional[Dict[str, Any]],
    variant_status: str,
    conflicting_organisms: List[str],
    limiting_factors: List[str],
    recommend_expert_review: bool,
    candidates: List[Dict[str, Any]],
    modifications_detected: List[Dict[str, Any]],
    comparator_hints: List[Dict[str, Any]],
) -> Dict[str, Any]:
  anchor = primary_hypothesis or leading_hypothesis
  return {
      "status": status,
      "label": label,
      "reason": reason,
      "identification_level": identification_level,
      "primary_hypothesis": primary_hypothesis,
      "leading_hypothesis": leading_hypothesis,
      "variant_status": variant_status,
      "conflicting_organisms": conflicting_organisms,
      "limiting_factors": limiting_factors,
      "recommend_expert_review": recommend_expert_review,
      "candidates": candidates,
      "modifications_detected": modifications_detected,
      "comparator_hints": comparator_hints,
      "llm_payload": _build_llm_payload(
          status=status,
          identification_level=identification_level,
          variant_status=variant_status,
          candidate=anchor,
          conflicting_organisms=conflicting_organisms,
          limiting_factors=limiting_factors,
          modifications_detected=modifications_detected,
          comparator_hints=comparator_hints,
      ),
  }


def evaluate_observation(
    kb: Dict[str, Any], observation: Dict[str, Any]
) -> Dict[str, Any]:
  """Единый конвейер оценки наблюдения по правилам KB 1.3."""
  validate_kb(kb)
  uncertain_label = (kb.get("uncertainty_and_abstention_policy") or {}).get(
      "uncertain_label", "indeterminate_or_insufficient_evidence"
  )

  obs_markers = observation.get("markers") or {}
  for m_id, state in obs_markers.items():
    if state not in DEFAULT_ALLOWED_STATES:
      return _unified_result(
          status="uncertain",
          label=uncertain_label,
          reason=f"Недопустимое состояние маркера '{m_id}': '{state}'.",
          identification_level="none",
          primary_hypothesis=None,
          leading_hypothesis=None,
          variant_status="invalid_input",
          conflicting_organisms=[],
          limiting_factors=[f"Недопустимое состояние маркера {m_id}: {state}."],
          recommend_expert_review=True,
          candidates=[],
          modifications_detected=[],
          comparator_hints=[],
      )

  # Шаг 1: контроль качества (с учётом того, требует ли кандидат внутр. структуры)
  qc_raw = observation.get("quality") or {}
  any_internal_needed = any(
      bool(org.get("requires_internal_structures_for_qc", True))
      for org in kb.get("organisms", [])
  )
  qc_result = check_image_quality(
      qc_raw, require_internal_structures=any_internal_needed
  )
  if not qc_result["passed"]:
    return _unified_result(
        status="uncertain",
        label=uncertain_label,
        reason="Снимок не прошёл контроль качества (Модуль 1).",
        identification_level="none",
        primary_hypothesis=None,
        leading_hypothesis=None,
        variant_status="indeterminate",
        conflicting_organisms=[],
        limiting_factors=qc_result["reasons"],
        recommend_expert_review=True,
        candidates=[],
        modifications_detected=[],
        comparator_hints=[],
    )

  calibrated = bool(observation.get("calibrated_scale", False))
  length_um = observation.get("length_um") if calibrated else None
  width_um = observation.get("width_um") if calibrated else None
  obs_shape = observation.get("shape")
  obs_shell_thickness = observation.get("shell_thickness")
  obs_color = observation.get("color")

  base_limiting_factors: List[str] = []
  if not calibrated:
    base_limiting_factors.append(
        "Отсутствует откалиброванный масштаб (мкм/px): сравнение размеров отключено."
    )

  candidates: List[Dict[str, Any]] = []
  confirmed_char_by_org: Dict[str, List[str]] = {}
  confirmed_char_variants_by_org: Dict[str, List[str]] = {}
  org_char_defined: Dict[str, bool] = {}
  modifications_detected: List[Dict[str, Any]] = []

  for org in kb.get("organisms", []):
    org_id = org["organism_id"]
    org_mods = org.get("shell_coat_modifications", [])
    org_has_char = False

    for mod in org_mods:
      trig_marker = mod.get("trigger_marker_id")
      trig_state = mod.get("trigger_state")
      if trig_marker and trig_state and obs_markers.get(trig_marker) == trig_state:
        modifications_detected.append({
            "organism_id": org_id,
            "modification_id": mod.get("modification_id"),
            "name": mod.get("name"),
            "interpretation": mod.get("interpretation"),
            "evidence": mod.get("evidence", []),
        })

    for var in org.get("variants", []):
      score = 0.0
      matched_evidence: List[str] = []
      confirmed_characteristic_markers: List[str] = []
      confirmed_supporting_markers: List[str] = []
      absent_markers: List[str] = []
      unobservable_markers: List[str] = []
      not_detected_markers: List[str] = []
      contradictions: List[str] = []
      size_warnings: List[str] = []
      size_not_evaluable = False

      var_markers = var.get("markers", [])
      if any(m.get("diagnostic_value") == "characteristic" for m in var_markers):
        org_has_char = True

      # Шаг 4 (предварительно по правилам KB): противоречащие маркеры
      for cm in var.get("contradicting_markers", []):
        m_id = cm["marker_id"]
        if obs_markers.get(m_id) == cm["when_state"]:
          contradictions.append(cm["reason"])

      # Шаг 2 и 3: состояния маркеров и characteristic
      for m in var_markers:
        m_id = m["marker_id"]
        state = obs_markers.get(m_id, "not_detected")
        diag_val = m.get("diagnostic_value", "contextual")
        weight = SCORE_WEIGHTS.get(diag_val, 0.0)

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
            contradictions.append(f"Отсутствует характерный признак: {m['name']}")
            score -= weight
          elif diag_val == "supporting":
            modifiable_by = m.get("modifiable_by", [])
            if org_id == "ASC_001" and "MOD_DECORTICATION" in modifiable_by:
              matched_evidence.append(
                  "Наружный слой не выявлен — возможна декортикация (MOD_DECORTICATION), вид не исключается."
              )
            else:
              score += SUPPORTING_ABSENT_PENALTY
        elif state == "unobservable":
          unobservable_markers.append(m["name"])
        else:
          not_detected_markers.append(m["name"])

      # Шаг 5: морфология и размеры
      if obs_shape and obs_shape == (var.get("shape") or {}).get("description"):
        score += 1.0
        matched_evidence.append(f"Форма совпадает: {obs_shape}")
      if obs_shell_thickness and obs_shell_thickness == (
          var.get("shell") or {}
      ).get("thickness"):
        score += 1.0
        matched_evidence.append(
            f"Толщина оболочки совпадает: {obs_shell_thickness}"
        )
      if obs_color and obs_color == (var.get("color") or {}).get("description"):
        score += 0.5
        matched_evidence.append(f"Цвет совпадает: {obs_color}")

      size_checks: List[Dict[str, Any]] = []
      if calibrated and (length_um is not None or width_um is not None):
        size_checks = match_size_ranges(
            length_um, width_um, var.get("size_ranges_um", [])
        )
        evaluable_checks = [
            s for s in size_checks if s.get("status") != "not_evaluable"
        ]
        if evaluable_checks:
          if any(s["matched"] for s in evaluable_checks):
            score += SIZE_MATCH_BONUS
            matched_evidence.append(
                "Размеры совпадают с одним из эталонных диапазонов источника."
            )
          else:
            score += SIZE_MISMATCH_PENALTY
            size_warnings.append(
                "Измеренные размеры не совпали с доступными диапазонами осей."
            )
        elif size_checks:
          size_not_evaluable = True
      elif calibrated:
        size_not_evaluable = True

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
          "size_not_evaluable": size_not_evaluable,
          "characteristic_confirmed": len(confirmed_characteristic_markers) > 0,
          "references": org.get("references", []),
      })

    org_char_defined[org_id] = org_has_char

  candidates.sort(key=lambda x: x["score"], reverse=True)

  best_by_organism: Dict[str, Dict[str, Any]] = {}
  for c in candidates:
    if c["organism_id"] not in best_by_organism:
      best_by_organism[c["organism_id"]] = c

  organism_candidates = sorted(
      best_by_organism.values(), key=lambda x: x["score"], reverse=True
  )

  if not organism_candidates:
    return _unified_result(
        status="uncertain",
        label=uncertain_label,
        reason="В базе знаний отсутствуют варианты для сравнения.",
        identification_level="none",
        primary_hypothesis=None,
        leading_hypothesis=None,
        variant_status="indeterminate",
        conflicting_organisms=[],
        limiting_factors=["Нет кандидатов для оценки."],
        recommend_expert_review=True,
        candidates=[],
        modifications_detected=[],
        comparator_hints=[],
    )

  conflicting_organisms = sorted(confirmed_char_by_org.keys())
  top_overall = organism_candidates[0]
  hints = _collect_comparator_hints(
      kb, top_overall["organism_id"], length_um, width_um, calibrated
  )

  # Конфликт characteristic-маркеров разных организмов
  if len(conflicting_organisms) > 1:
    top_conf = max(
        (c for c in organism_candidates if c["organism_id"] in conflicting_organisms),
        key=lambda x: x["score"],
    )
    limiting_factors = list(base_limiting_factors)
    limiting_factors.append(
        "Конфликт характерных признаков разных организмов: "
        + ", ".join(conflicting_organisms)
    )
    limiting_factors.extend(top_conf["contradictions"])
    limiting_factors.extend(top_conf["size_warnings"])
    return _unified_result(
        status="uncertain",
        label=uncertain_label,
        reason="Одновременно подтверждены характерные признаки разных организмов.",
        identification_level="none",
        primary_hypothesis=None,
        leading_hypothesis=top_conf,
        variant_status="indeterminate",
        conflicting_organisms=conflicting_organisms,
        limiting_factors=limiting_factors,
        recommend_expert_review=True,
        candidates=candidates,
        modifications_detected=modifications_detected,
        comparator_hints=hints,
    )

  # Нет подтверждённых characteristic-маркеров
  if len(conflicting_organisms) == 0:
    limiting_factors = list(base_limiting_factors)
    limiting_factors.append(
        "Не подтверждён ни один характерный (characteristic) маркер."
    )
    if top_overall["organism_id"] == "ASC_001":
      limiting_factors.append(
          "Для Ascaris lumbricoides в базе нет видоспецифичного characteristic-маркера; возможно перекрытие с Ascaris suum."
      )
    limiting_factors.extend(top_overall["contradictions"])
    limiting_factors.extend(top_overall["size_warnings"])

    has_support = (
        top_overall["score"] > 0
        or bool(top_overall["confirmed_supporting_markers"])
        or bool(top_overall["matched_evidence"])
    )
    id_level = (
        "genus_compatible"
        if (has_support and top_overall["organism_id"] == "ASC_001")
        else ("morphological_hypothesis" if has_support else "none")
    )

    return _unified_result(
        status="uncertain",
        label=uncertain_label,
        reason="Недостаточно данных для окончательной идентификации (нет подтверждённого characteristic-маркера).",
        identification_level=id_level,
        primary_hypothesis=None,
        leading_hypothesis=top_overall if has_support else None,
        variant_status="indeterminate",
        conflicting_organisms=[],
        limiting_factors=limiting_factors,
        recommend_expert_review=True,
        candidates=candidates,
        modifications_detected=modifications_detected,
        comparator_hints=hints,
    )

  # Один организм с подтверждённым characteristic-маркером
  target_org_id = conflicting_organisms[0]
  org_vars = [c for c in candidates if c["organism_id"] == target_org_id]
  org_vars.sort(
      key=lambda x: (x["characteristic_confirmed"], x["score"]), reverse=True
  )
  selected = org_vars[0]
  hints = _collect_comparator_hints(
      kb, target_org_id, length_um, width_um, calibrated
  )

  distinct_char_variants = set(
      confirmed_char_variants_by_org.get(target_org_id, [])
  )
  variant_status = (
      "ambiguous" if len(distinct_char_variants) > 1 else "resolved"
  )

  limiting_factors = list(base_limiting_factors)
  if variant_status == "ambiguous":
    limiting_factors.append(
        "Характерные признаки подтверждают несколько вариантов одного организма: "
        + ", ".join(sorted(distinct_char_variants))
    )
  if selected["contradictions"]:
    limiting_factors.extend(selected["contradictions"])
  if selected["size_warnings"]:
    limiting_factors.extend(selected["size_warnings"])
  if hints:
    limiting_factors.append(
        "Требуется дифференциальная оценка с компараторами: "
        + ", ".join(h["scientific_name"] for h in hints)
    )

  if selected["contradictions"]:
    return _unified_result(
        status="uncertain",
        label=uncertain_label,
        reason="Обнаружены противоречия у кандидата с характерным признаком.",
        identification_level="morphological_hypothesis",
        primary_hypothesis=None,
        leading_hypothesis=selected,
        variant_status=variant_status,
        conflicting_organisms=[],
        limiting_factors=limiting_factors,
        recommend_expert_review=True,
        candidates=candidates,
        modifications_detected=modifications_detected,
        comparator_hints=hints,
    )

  return _unified_result(
      status="candidate_identified",
      label=None,
      reason=None,
      identification_level="species_candidate",
      primary_hypothesis=selected,
      leading_hypothesis=None,
      variant_status=variant_status,
      conflicting_organisms=[],
      limiting_factors=limiting_factors,
      recommend_expert_review=True,
      candidates=candidates,
      modifications_detected=modifications_detected,
      comparator_hints=hints,
  )
