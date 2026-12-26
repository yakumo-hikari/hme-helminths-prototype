import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


SUPPORTED_SCHEMA_VERSIONS = {"1.3"}
DEFAULT_ALLOWED_STATES = ("present", "absent", "unobservable", "not_detected")
ALLOWED_TAXONOMY_LEVELS = {"genus_only", "species_candidate"}
SCORE_WEIGHTS = {
    "characteristic": 3.0,
    "supporting": 1.5,
    "contextual": 0.0,
}
SUPPORTING_ABSENT_PENALTY = -0.5
SIZE_MATCH_BONUS = 2.0
SIZE_MISMATCH_PENALTY = -1.5

ALTERNATIVE_LEVEL_RANK = {
    "strong_alternative": 4,
    "supported_alternative": 3,
    "preliminary_alternative": 2,
    "weak_match": 1,
}


class KnowledgeBaseError(ValueError):
  """Ошибка структуры, версии или целостности базы знаний HME."""


def _get_max_identification_level(
    kb: Dict[str, Any], org_id: str, org: Optional[Dict[str, Any]] = None
) -> str:
  """Возвращает допустимый потолок идентификации для организма из KB."""
  taxonomy_rules = kb.get("taxonomy_rules") or {}
  level_map = taxonomy_rules.get("organism_identification_levels") or {}
  if isinstance(level_map, dict) and org_id in level_map:
    return str(level_map[org_id])
  if isinstance(org, dict) and org.get("max_identification_level"):
    return str(org["max_identification_level"])
  return "species_candidate"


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
  level_map = taxonomy_rules.get("organism_identification_levels") or {}
  if not isinstance(level_map, dict):
    raise KnowledgeBaseError(
        "taxonomy_rules.organism_identification_levels должен быть объектом."
    )

  source_registry = kb.get("source_registry") or {}
  diff_comps = (kb.get("differential_comparisons") or {}).get("comparators") or []
  comparator_ids = {
      c.get("comparator_id")
      for c in diff_comps
      if isinstance(c, dict) and c.get("comparator_id")
  }

  warnings: List[str] = []
  seen_org_ids = set()
  seen_variant_ids = set()
  seen_marker_ids = set()
  org_by_id: Dict[str, Dict[str, Any]] = {}

  for org in organisms:
    org_id = org.get("organism_id")
    if not org_id:
      raise KnowledgeBaseError("Обнаружен организм без organism_id.")
    if org_id in seen_org_ids:
      raise KnowledgeBaseError(f"Дублирующийся organism_id: '{org_id}'.")
    seen_org_ids.add(org_id)
    org_by_id[org_id] = org

    if target_only and isinstance(allowed_ids, list) and org_id not in allowed_ids:
      raise KnowledgeBaseError(
          f"Организм '{org_id}' не входит в taxonomy_rules.allowed_organism_ids."
      )

    org_max_level = org.get("max_identification_level")
    if org_max_level is not None and org_max_level not in ALLOWED_TAXONOMY_LEVELS:
      raise KnowledgeBaseError(
          f"Некорректный max_identification_level '{org_max_level}' у '{org_id}'."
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

  for mapped_org_id, mapped_level in level_map.items():
    if mapped_level not in ALLOWED_TAXONOMY_LEVELS:
      raise KnowledgeBaseError(
          f"Некорректный уровень идентификации '{mapped_level}' для '{mapped_org_id}'."
      )
    if mapped_org_id not in org_by_id:
      warnings.append(
          f"organism_identification_levels ссылается на отсутствующий organism_id '{mapped_org_id}'."
      )
    else:
      org_level = org_by_id[mapped_org_id].get("max_identification_level")
      if org_level is not None and org_level != mapped_level:
        warnings.append(
            f"Расхождение уровня идентификации для '{mapped_org_id}': "
            f"taxonomy_rules='{mapped_level}', organism='{org_level}'."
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


def get_identification_level(
    kb: Dict[str, Any],
    organism_id: str,
) -> str:
  """Возвращает максимально допустимый уровень идентификации организма."""
  taxonomy_levels = (
      kb.get("taxonomy_rules") or {}
  ).get("organism_identification_levels") or {}

  organism_level = taxonomy_levels.get(organism_id)

  if organism_level is None:
    organism = next(
        (
            org
            for org in kb.get("organisms", [])
            if org.get("organism_id") == organism_id
        ),
        {},
    )
    organism_level = organism.get("max_identification_level")

  if organism_level not in ("genus_only", "species_candidate"):
    raise KnowledgeBaseError(
        f"Не задан допустимый уровень идентификации для {organism_id}."
    )

  return organism_level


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
  """Сравнивает размеры с каждым диапазоном отдельно."""
  matches: List[Dict[str, Any]] = []
  measurements = {"length": length_um, "width": width_um}

  for r in size_ranges:
    range_id = r.get("range_id", "unknown_range")
    range_type = r.get("range_type", "unspecified")
    measurement_origin = r.get("measurement_origin", "unspecified")
    evidence = r.get("evidence", [])
    source_ids = r.get("source_ids", evidence)

    overall_spec = r.get("overall_size")
    length_spec = r.get("length") if isinstance(r.get("length"), dict) else None
    width_spec = r.get("width") if isinstance(r.get("width"), dict) else None

    has_length = bool(
        length_spec
        and (length_spec.get("min") is not None or length_spec.get("max") is not None)
    )
    has_width = bool(
        width_spec
        and (width_spec.get("min") is not None or width_spec.get("max") is not None)
    )

    if not has_length and not has_width and isinstance(overall_spec, dict):
      matches.append({
          "range_id": range_id,
          "range_type": range_type,
          "measurement_origin": measurement_origin,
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
    is_two_sided_both_axes = True

    for axis, spec in (("length", length_spec), ("width", width_spec)):
      if not spec:
        continue
      min_val = spec.get("min")
      max_val = spec.get("max")
      if min_val is None and max_val is None:
        continue
      if min_val is None or max_val is None:
        is_two_sided_both_axes = False

      measured = measurements[axis]
      if measured is None:
        missing_axes += 1
        continue

      checked_axes += 1
      if min_val is not None and measured < min_val:
        within_all_checked = False
      if max_val is not None and measured > max_val:
        within_all_checked = False

    if not (has_length and has_width):
      is_two_sided_both_axes = False

    if checked_axes == 0 or missing_axes > 0:
      matches.append({
          "range_id": range_id,
          "range_type": range_type,
          "measurement_origin": measurement_origin,
          "source_ids": source_ids,
          "status": "not_evaluable",
          "matched": False,
          "reason": "Недостаточно измерений по осям диапазона.",
          "evidence": evidence,
      })
    elif not within_all_checked:
      matches.append({
          "range_id": range_id,
          "range_type": range_type,
          "measurement_origin": measurement_origin,
          "source_ids": source_ids,
          "status": "outside_range",
          "matched": False,
          "reason": "Измерение выходит за пределы проверяемого диапазона.",
          "evidence": evidence,
      })
    elif is_two_sided_both_axes:
      matches.append({
          "range_id": range_id,
          "range_type": range_type,
          "measurement_origin": measurement_origin,
          "source_ids": source_ids,
          "status": "matched",
          "matched": True,
          "reason": None,
          "evidence": evidence,
      })
    else:
      matches.append({
          "range_id": range_id,
          "range_type": range_type,
          "measurement_origin": measurement_origin,
          "source_ids": source_ids,
          "status": "partial_match",
          "matched": False,
          "reason": "Частичное размерное ограничение (неполные оси или односторонняя граница).",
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
    size_match: Optional[bool] = None
    size_status: Optional[str] = None
    if calibrated and (length_um is not None or width_um is not None):
      checks = match_size_ranges(
          length_um, width_um, comp.get("size_ranges_um", [])
      )
      if checks:
        if any(c["status"] == "matched" for c in checks):
          size_match = True
          size_status = "matched"
        elif any(c["status"] == "partial_match" for c in checks):
          size_match = False
          size_status = "partial_match"
        elif any(c["status"] == "outside_range" for c in checks):
          size_match = False
          size_status = "outside_range"
        else:
          size_match = False
          size_status = "not_evaluable"
    hints.append({
        "comparator_id": comp.get("comparator_id"),
        "scientific_name": comp.get("scientific_name"),
        "comparator_type": comp.get("comparator_type"),
        "size_compatible": size_match,
        "size_status": size_status,
        "interpretation": comp.get("interpretation", ""),
        "evidence": comp.get("evidence", []),
    })
  return hints


def _split_supporting_markers(
    org_id: str,
    supporting_markers: List[str],
    shared_marker_orgs: Dict[str, List[str]],
) -> Tuple[List[str], List[str]]:
  """Разделяет supporting-маркеры на специфичные для организма и общие."""
  specific_supporting: List[str] = []
  shared_supporting: List[str] = []

  for m_id in supporting_markers:
    orgs_with_marker = shared_marker_orgs.get(m_id) or []
    other_orgs = [o for o in orgs_with_marker if o != org_id]
    if other_orgs:
      shared_supporting.append(m_id)
    else:
      specific_supporting.append(m_id)

  return specific_supporting, shared_supporting


def _classify_alternative_level(
    *,
    groups_matched: int,
    has_char: bool,
    specific_supporting_markers: List[str],
    shared_supporting_markers: List[str],
    has_morph_match: bool,
    has_size_match: bool,
) -> str:
  """Классифицирует альтернативу (при groups_matched >= 2) по характеру совпадений."""
  if has_char:
    return "strong_alternative"

  if len(specific_supporting_markers) >= 2:
    return "supported_alternative"

  if specific_supporting_markers or (
      groups_matched == 3 and bool(shared_supporting_markers)
  ):
    return "preliminary_alternative"

  if shared_supporting_markers and not specific_supporting_markers:
    return "weak_match"

  if has_size_match and has_morph_match:
    return "preliminary_alternative"

  return "weak_match"


def _select_alternative_candidates(
    organism_candidates: List[Dict[str, Any]],
    anchor_org_id: Optional[str],
    present_markers: set,
    shared_marker_orgs: Dict[str, List[str]],
    conflicting_organisms: List[str],
) -> List[Dict[str, Any]]:
  """Отбирает альтернативных кандидатов по правилу >= 2 из 3 групп совпадений."""
  alternatives: List[Dict[str, Any]] = []
  conflict_set: Set[str] = set(conflicting_organisms)

  for cand in organism_candidates:
    org_id = cand["organism_id"]
    if org_id in conflict_set:
      continue
    if anchor_org_id and org_id == anchor_org_id:
      continue

    shared_present = sorted(
        m_id
        for m_id in present_markers
        if org_id in shared_marker_orgs.get(m_id, [])
    )
    char_markers = list(cand.get("confirmed_characteristic_markers") or [])
    supp_markers = list(cand.get("confirmed_supporting_markers") or [])
    contradictions = list(cand.get("contradictions") or [])
    size_warnings = list(cand.get("size_warnings") or [])
    absent_markers = list(cand.get("absent_markers") or [])

    has_size_match = any(
        c.get("status") in ("matched", "partial_match")
        for c in (cand.get("size_checks") or [])
    )
    has_morph_match = any(
        ev.startswith((
            "Форма совпадает:",
            "Толщина оболочки совпадает:",
            "Цвет совпадает:",
        ))
        for ev in (cand.get("matched_evidence") or [])
    )
    has_marker_match = bool(char_markers or supp_markers or shared_present)

    groups_matched = (
        int(has_size_match) + int(has_morph_match) + int(has_marker_match)
    )
    if groups_matched < 2:
      continue

    specific_supporting, shared_supporting = _split_supporting_markers(
        org_id=org_id,
        supporting_markers=supp_markers,
        shared_marker_orgs=shared_marker_orgs,
    )
    has_char = bool(char_markers)

    alt_level = _classify_alternative_level(
        groups_matched=groups_matched,
        has_char=has_char,
        specific_supporting_markers=specific_supporting,
        shared_supporting_markers=shared_supporting,
        has_morph_match=has_morph_match,
        has_size_match=has_size_match,
    )

    matched_groups: List[str] = []
    if has_size_match:
      matched_groups.append("size")
    if has_morph_match:
      matched_groups.append("morphology")
    if has_marker_match:
      matched_groups.append("markers")

    supporting_evidence: List[str] = []
    if char_markers:
      supporting_evidence.append(
          "Подтверждены характерные маркеры: " + ", ".join(char_markers) + "."
      )
    if specific_supporting:
      supporting_evidence.append(
          "Подтверждены специфичные поддерживающие маркеры: "
          + ", ".join(specific_supporting)
          + "."
      )
    if shared_supporting:
      supporting_evidence.append(
          "Подтверждены общие поддерживающие маркеры: "
          + ", ".join(shared_supporting)
          + "."
      )
    elif shared_present:
      supporting_evidence.append(
          "Общие подтверждённые маркеры: "
          + ", ".join(shared_present)
          + "."
      )
    for ev in cand.get("matched_evidence") or []:
      if ev.startswith((
          "Форма совпадает:",
          "Толщина оболочки совпадает:",
          "Цвет совпадает:",
          "Размеры полностью совпадают",
          "Частичное размерное соответствие",
      )):
        supporting_evidence.append(ev)

    limiting_evidence: List[str] = []
    if not has_char:
      limiting_evidence.append("Характерный маркер кандидата не подтверждён.")
    if absent_markers:
      limiting_evidence.append(
          "Зафиксировано отсутствие маркеров (absent): "
          + ", ".join(absent_markers)
          + "."
      )
    if contradictions:
      limiting_evidence.append(
          "Выявлены диагностические противоречия: "
          + "; ".join(contradictions)
          + "."
      )
    limiting_evidence.extend(size_warnings)
    if cand.get("size_not_evaluable"):
      limiting_evidence.append("Размерная оценка недоступна или неполна.")

    reasons_not_confirmed: List[str] = []
    if not has_char:
      reasons_not_confirmed.append(
          "Характерный маркер кандидата не подтверждён."
      )
    if contradictions:
      reasons_not_confirmed.append(
          "Есть диагностические противоречия: " + "; ".join(contradictions)
      )
    if size_warnings:
      reasons_not_confirmed.append(
          "Ограничения по размерам: " + "; ".join(size_warnings)
      )
    if anchor_org_id and not reasons_not_confirmed:
      reasons_not_confirmed.append(
          "Не выбран в качестве ведущей гипотезы по совокупности критериев."
      )

    alternatives.append({
        "organism_id": org_id,
        "scientific_name": cand["scientific_name"],
        "variant_id": cand["variant_id"],
        "variant_name": cand["variant_name"],
        "score": cand["score"],
        "alternative_level": alt_level,
        "matched_groups": matched_groups,
        "shared_markers": shared_present,
        "specific_supporting_markers": specific_supporting,
        "shared_supporting_markers": shared_supporting,
        "confirmed_characteristic_markers": char_markers,
        "confirmed_supporting_markers": supp_markers,
        "absent_markers": absent_markers,
        "supporting_evidence": supporting_evidence,
        "limiting_evidence": limiting_evidence,
        "contradictions": contradictions,
        "size_warnings": size_warnings,
        "reasons_not_confirmed": reasons_not_confirmed,
    })

  alternatives.sort(
      key=lambda x: (
          ALTERNATIVE_LEVEL_RANK.get(x["alternative_level"], 0),
          x["score"],
      ),
      reverse=True,
  )
  return alternatives


def _build_candidate_identification(
    *,
    status: str,
    identification_status: str,
    identification_level: str,
    candidate: Optional[Dict[str, Any]],
    variant_status: str,
    reason: Optional[str],
) -> Dict[str, Any]:
  """Единый машинный блок статуса идентификации для отчёта и LLM payload."""
  species_confirmed = (
      status == "candidate_identified"
      and identification_status == "identified"
      and identification_level == "species_candidate"
      and candidate is not None
  )
  return {
      "status": status,
      "identification_status": identification_status,
      "identification_level": identification_level,
      "species_confirmed": species_confirmed,
      "variant_status": variant_status,
      "organism_id": candidate["organism_id"] if candidate else None,
      "scientific_name": candidate["scientific_name"] if candidate else None,
      "variant_id": candidate["variant_id"] if candidate else None,
      "reason": reason,
  }


def _build_llm_payload(
    *,
    status: str,
    identification_status: str,
    identification_level: str,
    variant_status: str,
    candidate: Optional[Dict[str, Any]],
    alternative_candidates: List[Dict[str, Any]],
    conflicting_organisms: List[str],
    conflicting_evidence: List[Dict[str, Any]],
    limiting_factors: List[str],
    modifications_detected: List[Dict[str, Any]],
    comparator_hints: List[Dict[str, Any]],
) -> Dict[str, Any]:
  """Структурированный payload для Neuro-Judge / LLM без права переоценки."""
  base = {
      "status": status,
      "identification_status": identification_status,
      "identification_level": identification_level,
      "candidate_identification": _build_candidate_identification(
          status=status,
          identification_status=identification_status,
          identification_level=identification_level,
          candidate=candidate,
          variant_status=variant_status,
          reason=None,
      ),
      "variant_status": variant_status,
      "alternative_candidates": alternative_candidates,
      "modifications_detected": modifications_detected,
      "comparator_hints": comparator_hints,
      "conflicting_organisms": conflicting_organisms,
      "conflicting_evidence": conflicting_evidence,
      "limiting_factors": limiting_factors,
      "grounding_rules": {
          "allow_new_markers": False,
          "allow_status_override": False,
          "allow_confidence_upgrade": False,
      },
  }
  if candidate is None:
    return {
        **base,
        "organism_id": None,
        "variant_id": None,
        "confirmed_characteristic_markers": [],
        "confirmed_supporting_markers": [],
        "absent_markers": [],
        "unobservable_markers": [],
        "not_detected_markers": [],
        "contradictions": [],
        "size_evidence": [],
        "score": None,
    }

  size_evidence = [
      {
          "range_id": s["range_id"],
          "range_type": s["range_type"],
          "measurement_origin": s.get("measurement_origin", "unspecified"),
          "status": s["status"],
          "matched": s["matched"],
          "evidence": s["evidence"],
      }
      for s in candidate.get("size_checks", [])
      if s.get("status") in ("matched", "partial_match")
  ]

  return {
      **base,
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
      "score": candidate["score"],
  }


def _unified_result(
    *,
    status: str,
    identification_status: str,
    label: Optional[str],
    reason: Optional[str],
    identification_level: str,
    primary_hypothesis: Optional[Dict[str, Any]],
    leading_hypothesis: Optional[Dict[str, Any]],
    alternative_candidates: List[Dict[str, Any]],
    variant_status: str,
    conflicting_organisms: List[str],
    conflicting_evidence: List[Dict[str, Any]],
    limiting_factors: List[str],
    recommend_expert_review: bool,
    candidates: List[Dict[str, Any]],
    modifications_detected: List[Dict[str, Any]],
    comparator_hints: List[Dict[str, Any]],
) -> Dict[str, Any]:
  anchor = (
      primary_hypothesis
      if status == "candidate_identified"
      else leading_hypothesis
  )
  candidate_identification = _build_candidate_identification(
      status=status,
      identification_status=identification_status,
      identification_level=identification_level,
      candidate=anchor,
      variant_status=variant_status,
      reason=reason,
  )
  return {
      "status": status,
      "identification_status": identification_status,
      "identification_level": identification_level,
      "candidate_identification": candidate_identification,
      "label": label,
      "reason": reason,
      "primary_hypothesis": primary_hypothesis,
      "leading_hypothesis": leading_hypothesis,
      "morphological_hypothesis": leading_hypothesis or primary_hypothesis,
      "alternative_candidates": alternative_candidates,
      "variant_status": variant_status,
      "conflicting_organisms": conflicting_organisms,
      "conflicting_evidence": conflicting_evidence,
      "limiting_factors": limiting_factors,
      "recommend_expert_review": recommend_expert_review,
      "candidates": candidates,
      "modifications_detected": modifications_detected,
      "comparator_hints": comparator_hints,
      "llm_payload": _build_llm_payload(
          status=status,
          identification_status=identification_status,
          identification_level=identification_level,
          variant_status=variant_status,
          candidate=anchor,
          alternative_candidates=alternative_candidates,
          conflicting_organisms=conflicting_organisms,
          conflicting_evidence=conflicting_evidence,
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
          identification_status="none",
          label=uncertain_label,
          reason=f"Недопустимое состояние маркера '{m_id}': '{state}'.",
          identification_level="none",
          primary_hypothesis=None,
          leading_hypothesis=None,
          alternative_candidates=[],
          variant_status="invalid_input",
          conflicting_organisms=[],
          conflicting_evidence=[],
          limiting_factors=[f"Недопустимое состояние маркера {m_id}: {state}."],
          recommend_expert_review=True,
          candidates=[],
          modifications_detected=[],
          comparator_hints=[],
      )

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
        identification_status="none",
        label=uncertain_label,
        reason="Снимок не прошёл контроль качества (Модуль 1).",
        identification_level="none",
        primary_hypothesis=None,
        leading_hypothesis=None,
        alternative_candidates=[],
        variant_status="indeterminate",
        conflicting_organisms=[],
        conflicting_evidence=[],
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

  org_by_id = {org["organism_id"]: org for org in kb.get("organisms", [])}

  marker_orgs: Dict[str, set] = {}
  for org in kb.get("organisms", []):
    for var in org.get("variants", []):
      for m in var.get("markers", []):
        m_id = m.get("marker_id")
        if m_id:
          marker_orgs.setdefault(m_id, set()).add(org["organism_id"])
  shared_marker_orgs = {
      m_id: sorted(orgs) for m_id, orgs in marker_orgs.items() if len(orgs) > 1
  }
  present_markers = {
      m_id for m_id, st in obs_markers.items() if st == "present"
  }

  candidates: List[Dict[str, Any]] = []
  confirmed_char_by_org: Dict[str, List[str]] = {}
  confirmed_char_variants_by_org: Dict[str, List[str]] = {}
  modifications_detected: List[Dict[str, Any]] = []

  for org in kb.get("organisms", []):
    org_id = org["organism_id"]
    org_mods = org.get("shell_coat_modifications", [])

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
      size_partial_matches_count = 0

      var_markers = var.get("markers", [])

      for cm in var.get("contradicting_markers", []):
        m_id = cm["marker_id"]
        if obs_markers.get(m_id) == cm["when_state"]:
          contradictions.append(cm["reason"])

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
        full_matches = [s for s in size_checks if s.get("status") == "matched"]
        partial_matches = [
            s for s in size_checks if s.get("status") == "partial_match"
        ]
        outside_checks = [
            s for s in size_checks if s.get("status") == "outside_range"
        ]
        size_partial_matches_count = len(partial_matches)

        if full_matches:
          score += SIZE_MATCH_BONUS
          matched_evidence.append(
              "Размеры полностью совпадают с эталонным диапазоном источника."
          )
        elif outside_checks:
          score += SIZE_MISMATCH_PENALTY
          size_warnings.append(
              "Измеренные размеры вышли за пределы проверяемых диапазонов."
          )
        elif partial_matches:
          matched_evidence.append(
              "Частичное размерное соответствие (без бонуса полного диапазона)."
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
          "size_partial_matches_count": size_partial_matches_count,
          "characteristic_confirmed": len(confirmed_characteristic_markers) > 0,
          "references": org.get("references", []),
      })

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
        identification_status="none",
        label=uncertain_label,
        reason="В базе знаний отсутствуют варианты для сравнения.",
        identification_level="none",
        primary_hypothesis=None,
        leading_hypothesis=None,
        alternative_candidates=[],
        variant_status="indeterminate",
        conflicting_organisms=[],
        conflicting_evidence=[],
        limiting_factors=["Нет кандидатов для оценки."],
        recommend_expert_review=True,
        candidates=[],
        modifications_detected=[],
        comparator_hints=[],
    )

  conflicting_organisms = sorted(confirmed_char_by_org.keys())

  if len(conflicting_organisms) > 1:
    conflicting_evidence: List[Dict[str, Any]] = []
    for org_id in conflicting_organisms:
      org_cands = [c for c in candidates if c["organism_id"] == org_id]
      best_c = max(
          org_cands,
          key=lambda x: (x["characteristic_confirmed"], x["score"]),
      )
      conflicting_evidence.append({
          "organism_id": org_id,
          "scientific_name": best_c["scientific_name"],
          "variant_id": best_c["variant_id"],
          "variant_name": best_c["variant_name"],
          "confirmed_characteristic_markers": sorted(
              set(confirmed_char_by_org.get(org_id, []))
          ),
          "confirmed_supporting_markers": best_c[
              "confirmed_supporting_markers"
          ],
          "contradictions": best_c["contradictions"],
          "score": best_c["score"],
      })

    limiting_factors = list(base_limiting_factors)
    limiting_factors.append(
        "Конфликт характерных признаков разных организмов: "
        + ", ".join(conflicting_organisms)
    )
    for ev in conflicting_evidence:
      limiting_factors.extend(ev["contradictions"])

    alternatives = _select_alternative_candidates(
        organism_candidates=organism_candidates,
        anchor_org_id=None,
        present_markers=present_markers,
        shared_marker_orgs=shared_marker_orgs,
        conflicting_organisms=conflicting_organisms,
    )
    hints = _collect_comparator_hints(
        kb, conflicting_organisms[0], length_um, width_um, calibrated
    )
    return _unified_result(
        status="uncertain",
        identification_status="uncertain",
        label=uncertain_label,
        reason="Одновременно подтверждены характерные признаки разных организмов.",
        identification_level="none",
        primary_hypothesis=None,
        leading_hypothesis=None,
        alternative_candidates=alternatives,
        variant_status="indeterminate",
        conflicting_organisms=conflicting_organisms,
        conflicting_evidence=conflicting_evidence,
        limiting_factors=limiting_factors,
        recommend_expert_review=True,
        candidates=candidates,
        modifications_detected=modifications_detected,
        comparator_hints=hints,
    )

  if len(conflicting_organisms) == 0:
    max_score = organism_candidates[0]["score"]
    tied_top = [
        c for c in organism_candidates if c["score"] == max_score and max_score > 0
    ]
    is_tied = len(tied_top) > 1
    top_overall = None if is_tied else organism_candidates[0]

    limiting_factors = list(base_limiting_factors)
    limiting_factors.append(
        "Не подтверждён ни один характерный (characteristic) маркер."
    )
    if shared_marker_orgs and any(m in present_markers for m in shared_marker_orgs):
      limiting_factors.append(
          "Обнаружен общий поддерживающий маркер (недостаточно для видовой идентификации)."
      )

    if is_tied:
      tied_names = ", ".join(
          f"{c['scientific_name']} ({c['organism_id']})" for c in tied_top
      )
      limiting_factors.append(
          f"Равенство баллов ({max_score}) без характерного признака: {tied_names}."
      )
      alternatives = _select_alternative_candidates(
          organism_candidates=organism_candidates,
          anchor_org_id=None,
          present_markers=present_markers,
          shared_marker_orgs=shared_marker_orgs,
          conflicting_organisms=[],
      )
      return _unified_result(
          status="uncertain",
          identification_status="none",
          label=uncertain_label,
          reason="Недостаточно данных и зафиксировано равенство баллов между кандидатами.",
          identification_level="none",
          primary_hypothesis=None,
          leading_hypothesis=None,
          alternative_candidates=alternatives,
          variant_status="indeterminate",
          conflicting_organisms=[],
          conflicting_evidence=[],
          limiting_factors=limiting_factors,
          recommend_expert_review=True,
          candidates=candidates,
          modifications_detected=modifications_detected,
          comparator_hints=[],
      )

    assert top_overall is not None
    hints = _collect_comparator_hints(
        kb, top_overall["organism_id"], length_um, width_um, calibrated
    )
    if top_overall["organism_id"] == "ASC_001":
      limiting_factors.append(
          "Для Ascaris lumbricoides в базе нет видоспецифичного characteristic-маркера; возможно перекрытие с Ascaris suum."
      )
    limiting_factors.extend(top_overall["contradictions"])
    limiting_factors.extend(top_overall["size_warnings"])

    has_support = bool(top_overall["confirmed_supporting_markers"]) or (
        top_overall["score"] > 0 and bool(top_overall["matched_evidence"])
    )
    id_status = "uncertain" if has_support else "none"
    id_level = (
        get_identification_level(kb, top_overall["organism_id"])
        if has_support and top_overall["organism_id"] == "ASC_001"
        else ("morphological_hypothesis" if has_support else "none")
    )
    leading = top_overall if has_support else None
    alternatives = _select_alternative_candidates(
        organism_candidates=organism_candidates,
        anchor_org_id=leading["organism_id"] if leading else None,
        present_markers=present_markers,
        shared_marker_orgs=shared_marker_orgs,
        conflicting_organisms=[],
    )

    return _unified_result(
        status="uncertain",
        identification_status=id_status,
        label=uncertain_label,
        reason="Недостаточно данных для окончательной идентификации (нет подтверждённого characteristic-маркера).",
        identification_level=id_level,
        primary_hypothesis=None,
        leading_hypothesis=leading,
        alternative_candidates=alternatives,
        variant_status="indeterminate",
        conflicting_organisms=[],
        conflicting_evidence=[],
        limiting_factors=limiting_factors,
        recommend_expert_review=True,
        candidates=candidates,
        modifications_detected=modifications_detected,
        comparator_hints=hints,
    )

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

  alternatives = _select_alternative_candidates(
      organism_candidates=organism_candidates,
      anchor_org_id=target_org_id,
      present_markers=present_markers,
      shared_marker_orgs=shared_marker_orgs,
      conflicting_organisms=[],
  )

  if selected["contradictions"]:
    return _unified_result(
        status="uncertain",
        identification_status="uncertain",
        label=uncertain_label,
        reason="Обнаружены противоречия у кандидата с характерным признаком.",
        identification_level="morphological_hypothesis",
        primary_hypothesis=None,
        leading_hypothesis=selected,
        alternative_candidates=alternatives,
        variant_status=variant_status,
        conflicting_organisms=[],
        conflicting_evidence=[],
        limiting_factors=limiting_factors,
        recommend_expert_review=True,
        candidates=candidates,
        modifications_detected=modifications_detected,
        comparator_hints=hints,
    )

  identification_level = get_identification_level(kb, target_org_id)
  return _unified_result(
      status="candidate_identified",
      identification_status="identified",
      label=None,
      reason=None,
      identification_level=identification_level,
      primary_hypothesis=selected,
      leading_hypothesis=None,
      alternative_candidates=alternatives,
      variant_status=variant_status,
      conflicting_organisms=[],
      conflicting_evidence=[],
      limiting_factors=limiting_factors,
      recommend_expert_review=True,
      candidates=candidates,
      modifications_detected=modifications_detected,
      comparator_hints=hints,
  )
