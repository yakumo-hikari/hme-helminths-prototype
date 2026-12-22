import base64
from datetime import datetime
import json
from typing import Any, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from hme_engine import (
    KnowledgeBaseError,
    evaluate_observation,
    get_kb_marker_catalog,
    load_kb,
)
import streamlit as st

CASES_SCHEMA_VERSION = "1.3"

st.set_page_config(
    page_title="HME — Морфологическая оценка яиц гельминтов", layout="wide"
)
st.title("HME — Прототип морфологической оценки яиц гельминтов")
st.caption(
    "Ручной ввод наблюдений лаборантом-оператором (CV-модуль не подключён; "
    "загрузка фото используется только для хранения и визуального контроля)."
)

try:
  kb = load_kb("helminths_kb_v1.3.json")
except KnowledgeBaseError as exc:
  st.error(f"Ошибка базы знаний: {exc}")
  st.stop()

with st.expander(
    f"Организмы в базе знаний ({len(kb.get('organisms', []))})",
    expanded=False,
):
  kb_organisms_rows = [
      {
          "Код": org.get("organism_id", ""),
          "Вид": org.get("scientific_name", ""),
          "Группа": org.get("taxonomic_group", ""),
          "Стадия": org.get("diagnostic_stage", ""),
      }
      for org in kb.get("organisms", [])
  ]
  st.table(kb_organisms_rows)

KB_MARKERS = get_kb_marker_catalog(kb)


def collect_kb_options(
    kb_data: Dict[str, Any],
) -> Tuple[List[str], List[str], List[str]]:
  shapes: List[str] = []
  thicknesses: List[str] = []
  colors: List[str] = []

  def _add(target: List[str], val: Optional[str]) -> None:
    if val and val not in target:
      target.append(val)

  for org in kb_data.get("organisms", []):
    for var in org.get("variants", []):
      shape_obj = var.get("shape") or {}
      _add(shapes, shape_obj.get("description"))
      _add(shapes, shape_obj.get("alternative_description"))
      _add(thicknesses, (var.get("shell") or {}).get("thickness"))
      color_obj = var.get("color") or {}
      _add(colors, color_obj.get("description"))
      _add(colors, color_obj.get("alternative_description"))

  return ([""] + shapes, [""] + thicknesses, [""] + colors)


KB_SHAPES, KB_THICKNESSES, KB_COLORS = collect_kb_options(kb)


def _gh_config() -> Optional[Dict[str, str]]:
  token = st.secrets.get("GITHUB_TOKEN", "")
  repo = st.secrets.get("GITHUB_REPO", "yakumo-hikari/hme-helminths-prototype")
  path = st.secrets.get("GITHUB_CASES_PATH", "saved_cases.json")
  branch = st.secrets.get("GITHUB_BRANCH", "main")
  if not token or not repo or not path:
    return None
  return {
      "token": str(token).strip(),
      "repo": str(repo).strip(),
      "path": str(path).strip().lstrip("/"),
      "branch": str(branch).strip() or "main",
  }


def load_cases_from_github(
    cfg: Dict[str, str],
) -> Tuple[List[Dict[str, Any]], Optional[str], Optional[str]]:
  url = (
      f"https://api.github.com/repos/{cfg['repo']}/contents/{cfg['path']}"
      f"?ref={cfg['branch']}"
  )
  req = Request(
      url,
      headers={
          "Authorization": f"Bearer {cfg['token']}",
          "Accept": "application/vnd.github+json",
          "User-Agent": "hme-streamlit-prototype",
      },
      method="GET",
  )
  try:
    with urlopen(req, timeout=15) as resp:
      payload = json.loads(resp.read().decode("utf-8"))
    sha = payload.get("sha")
    encoded = payload.get("content", "").replace("\n", "")
    raw_text = base64.b64decode(encoded).decode("utf-8") if encoded else "[]"
    parsed = json.loads(raw_text)
    if not isinstance(parsed, list):
      return [], sha, "Файл журнала содержит не список кейсов."
    return parsed, sha, None
  except HTTPError as e:
    if e.code == 404:
      return [], None, None
    return [], None, f"Ошибка GitHub API ({e.code}) при чтении журнала."
  except (URLError, json.JSONDecodeError, ValueError) as e:
    return [], None, f"Ошибка чтения журнала с GitHub: {e}"


def save_cases_to_github(
    cfg: Dict[str, str],
    cases: List[Dict[str, Any]],
    sha: Optional[str],
    commit_message: str,
) -> Tuple[Optional[str], Optional[str]]:
  url = f"https://api.github.com/repos/{cfg['repo']}/contents/{cfg['path']}"
  content_str = json.dumps(cases, ensure_ascii=False, indent=2)
  encoded_content = base64.b64encode(content_str.encode("utf-8")).decode("utf-8")

  body: Dict[str, Any] = {
      "message": commit_message,
      "content": encoded_content,
      "branch": cfg["branch"],
  }
  if sha:
    body["sha"] = sha

  req = Request(
      url,
      data=json.dumps(body).encode("utf-8"),
      headers={
          "Authorization": f"Bearer {cfg['token']}",
          "Accept": "application/vnd.github+json",
          "Content-Type": "application/json",
          "User-Agent": "hme-streamlit-prototype",
      },
      method="PUT",
  )
  try:
    with urlopen(req, timeout=20) as resp:
      result = json.loads(resp.read().decode("utf-8"))
    new_sha = (result.get("content") or {}).get("sha")
    return new_sha, None
  except HTTPError as e:
    detail = e.read().decode("utf-8", errors="ignore")
    if e.code == 409:
      return sha, (
          "Конфликт версий файла на GitHub (409 SHA mismatch). Нажмите "
          "«Синхронизировать с GitHub» и повторите сохранение."
      )
    return sha, f"Ошибка GitHub API ({e.code}) при сохранении: {detail[:200]}"
  except URLError as e:
    return sha, f"Сетевая ошибка при сохранении на GitHub: {e}"


gh_cfg = _gh_config()

if "saved_cases" not in st.session_state:
  if gh_cfg:
    loaded, file_sha, load_err = load_cases_from_github(gh_cfg)
    st.session_state["saved_cases"] = loaded
    st.session_state["cases_sha"] = file_sha
    if load_err:
      st.warning(load_err)
  else:
    st.session_state["saved_cases"] = []
    st.session_state["cases_sha"] = None

if "cases_sha" not in st.session_state:
  st.session_state["cases_sha"] = None
if "last_run" not in st.session_state:
  st.session_state["last_run"] = None
if "confirm_clear_all" not in st.session_state:
  st.session_state["confirm_clear_all"] = False


def persist_cases(updated_cases: List[Dict[str, Any]], message: str) -> bool:
  if not gh_cfg:
    st.session_state["saved_cases"] = updated_cases
    return True
  new_sha, err = save_cases_to_github(
      gh_cfg, updated_cases, st.session_state.get("cases_sha"), message
  )
  if err:
    st.error(err)
    return False
  st.session_state["cases_sha"] = new_sha
  st.session_state["saved_cases"] = updated_cases
  return True


def _normalize_case_record(item: Dict[str, Any]) -> Dict[str, Any]:
  rep = item.get("report") or {}
  inp = item.get("inputs") or {}
  return {
      "schema_version": item.get("schema_version", "legacy"),
      "case_id": item.get("case_id", ""),
      "title": item.get("title", "Без названия"),
      "timestamp": item.get("timestamp", ""),
      "image_name": item.get("image_name"),
      "image_mime": item.get("image_mime"),
      "image_b64": item.get("image_b64"),
      "inputs": inp,
      "report": rep,
  }


def _format_identification_level(level: Optional[str]) -> str:
  mapping = {
      "species_candidate": "Кандидат видового уровня (требует проверки)",
      "genus_compatible": "Совместимость с родом / перекрытие видов",
      "morphological_hypothesis": "Морфологическая гипотеза (не подтверждена)",
      "none": "Не определено",
  }
  return mapping.get(level or "none", "Не определено")


# Раздел 1. Исследование
st.header("1. Исследование")
col_left, col_right = st.columns([1, 1.2])

with col_left:
  case_title = st.text_input(
      "Название / метка кейса",
      placeholder="Например: Препарат №12 — контроль",
  )
  uploaded_file = st.file_uploader(
      "Снимок для архива и визуального контроля (PNG/JPG)",
      type=["png", "jpg", "jpeg"],
  )
  image_b64 = None
  image_mime = None
  image_name = None
  if uploaded_file is not None:
    file_bytes = uploaded_file.getvalue()
    image_b64 = base64.b64encode(file_bytes).decode("utf-8")
    image_mime = uploaded_file.type or "image/png"
    image_name = uploaded_file.name
    st.image(
        file_bytes,
        caption=f"Загруженный файл: {image_name}",
        use_container_width=True,
    )
    if len(file_bytes) > 1_500_000:
      st.caption(
          "Примечание: крупные изображения увеличивают размер JSON-журнала "
          "в репозитории."
      )

  st.markdown("**Техническое качество снимка**")
  is_focused = st.checkbox("Фокус и резкость подтверждены", value=False)
  adequate_lighting = st.checkbox("Освещение и контраст достаточны", value=False)
  boundaries_visible = st.checkbox("Границы объекта чётко видны", value=False)
  internal_readable = st.checkbox("Внутренние структуры различимы", value=False)

  st.markdown("**Калибровка и размеры**")
  calibrated_scale = st.checkbox("Масштаб откалиброван (мкм/px)", value=False)
  length_input = st.number_input(
      "Длина (мкм, 0 = не введено)",
      min_value=0.0,
      max_value=300.0,
      value=0.0,
      step=1.0,
      disabled=not calibrated_scale,
  )
  width_input = st.number_input(
      "Ширина (мкм, 0 = не введено)",
      min_value=0.0,
      max_value=300.0,
      value=0.0,
      step=1.0,
      disabled=not calibrated_scale,
  )

with col_right:
  st.markdown("**Морфологические характеристики**")
  shape = st.selectbox("Форма объекта", KB_SHAPES, index=0)
  shell_thickness = st.selectbox("Толщина оболочки", KB_THICKNESSES, index=0)
  color = st.selectbox("Окраска", KB_COLORS, index=0)

  st.markdown("**Диагностические маркеры**")
  states = ["not_detected", "present", "absent", "unobservable"]
  state_labels = {
      "not_detected": "Не выявлено / не оценивалось",
      "present": "Присутствует",
      "absent": "Достоверно отсутствует",
      "unobservable": "Невозможно оценить",
  }
  markers_input: Dict[str, str] = {}
  for m in KB_MARKERS:
    m_id = m["marker_id"]
    markers_input[m_id] = st.selectbox(
        m["label_ru"],
        states,
        index=0,
        format_func=lambda s: state_labels[s],
        key=f"mk_{m_id}",
    )

  run_clicked = st.button("Выполнить оценку", type="primary")
  if run_clicked:
    observation = {
        "quality": {
            "is_focused": is_focused,
            "adequate_lighting": adequate_lighting,
            "boundaries_visible": boundaries_visible,
            "internal_structures_readable": internal_readable,
        },
        "calibrated_scale": calibrated_scale,
        "length_um": (
            length_input if (calibrated_scale and length_input > 0) else None
        ),
        "width_um": (
            width_input if (calibrated_scale and width_input > 0) else None
        ),
        "shape": shape or None,
        "shell_thickness": shell_thickness or None,
        "color": color or None,
        "markers": markers_input,
    }
    report = evaluate_observation(kb, observation)
    title = case_title.strip() or (
        f"Исследование #{len(st.session_state['saved_cases']) + 1}"
    )
    st.session_state["last_run"] = {
        "schema_version": CASES_SCHEMA_VERSION,
        "case_id": f"CASE_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}",
        "title": title,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "image_name": image_name,
        "image_mime": image_mime,
        "image_b64": image_b64,
        "inputs": observation,
        "report": report,
    }

# Раздел 2. Результат анализа
st.divider()
st.header("2. Результат анализа")
last_run = st.session_state.get("last_run")
if last_run is None:
  st.caption("Введите данные исследования и нажмите «Выполнить оценку».")
else:
  report = last_run["report"]
  status = report.get("status", "uncertain")
  level_text = _format_identification_level(report.get("identification_level"))

  if status == "candidate_identified" and report.get("primary_hypothesis"):
    hyp = report["primary_hypothesis"]
    st.success(
        f"Гипотеза: {hyp['scientific_name']} ({hyp['variant_name']}) — {level_text}"
    )
  else:
    lead = report.get("leading_hypothesis")
    lead_text = (
        f"Ведущая гипотеза: {lead['scientific_name']} ({lead['variant_name']})"
        if lead
        else "Ведущая гипотеза не сформирована"
    )
    st.warning(f"Результат неопределённый — {lead_text}. {level_text}.")
    if report.get("reason"):
      st.write(report["reason"])

  if report.get("conflicting_evidence"):
    st.markdown("**Конфликтующие гипотезы:**")
    for ev in report["conflicting_evidence"]:
      st.write(
          f"- {ev.get('scientific_name')} ({ev.get('organism_id')}): "
          f"характерные маркеры {ev.get('confirmed_characteristic_markers')}, "
          f"балл {ev.get('score')}"
      )

  anchor = report.get("primary_hypothesis") or report.get("leading_hypothesis")
  if anchor and anchor.get("matched_evidence"):
    st.markdown("**Подтверждённые признаки:**")
    for item_ev in anchor["matched_evidence"]:
      st.write(f"- {item_ev}")

  if anchor and anchor.get("contradictions"):
    st.markdown("**Противоречия:**")
    for c_msg in anchor["contradictions"]:
      st.write(f"- {c_msg}")

  if report.get("limiting_factors"):
    st.markdown("**Ограничения интерпретации:**")
    for lf in report["limiting_factors"]:
      st.write(f"- {lf}")

  if report.get("recommend_expert_review", True):
    st.info("Требуется проверка врачом-паразитологом / экспертом.")

  if st.button("Сохранить в историю"):
    existing_ids = {c.get("case_id") for c in st.session_state["saved_cases"]}
    if last_run["case_id"] in existing_ids:
      st.info("Этот результат уже сохранён в истории.")
    else:
      updated = st.session_state["saved_cases"] + [last_run]
      if persist_cases(updated, f"Add case {last_run['case_id']}"):
        st.success(f"Запись «{last_run['title']}» сохранена.")

  with st.expander("Подробности анализа"):
    st.json(
        {
            "identification_level": report.get("identification_level"),
            "variant_status": report.get("variant_status"),
            "conflicting_organisms": report.get("conflicting_organisms"),
            "conflicting_evidence": report.get("conflicting_evidence"),
            "modifications_detected": report.get("modifications_detected"),
            "comparator_hints": report.get("comparator_hints"),
            "candidates": report.get("candidates"),
            "llm_payload": report.get("llm_payload"),
        }
    )

# Раздел 3. История исследований
st.divider()
hdr_1, hdr_2 = st.columns([4, 1])
with hdr_1:
  st.header("3. История исследований")
with hdr_2:
  if gh_cfg and st.button("Синхронизировать с GitHub"):
    loaded, file_sha, load_err = load_cases_from_github(gh_cfg)
    if load_err:
      st.error(load_err)
    else:
      st.session_state["saved_cases"] = loaded
      st.session_state["cases_sha"] = file_sha
      st.rerun()

if not gh_cfg:
  st.caption(
      "Облачное хранилище не настроено: записи хранятся только в текущей сессии."
  )

raw_cases = st.session_state.get("saved_cases") or []
cases = [_normalize_case_record(c) for c in raw_cases]

if not cases:
  st.caption("История пуста.")
else:
  export_data = json.dumps(cases, ensure_ascii=False, indent=2).encode("utf-8")
  exp_col, clr_col = st.columns([2, 1])
  with exp_col:
    st.download_button(
        "Экспортировать историю (JSON)",
        data=export_data,
        file_name=f"hme_history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
        mime="application/json",
    )
  with clr_col:
    if not st.session_state["confirm_clear_all"]:
      if st.button("Очистить всю историю"):
        st.session_state["confirm_clear_all"] = True
        st.rerun()
    else:
      if st.button("Подтвердить удаление всех записей"):
        if persist_cases([], "Clear all HME cases"):
          st.session_state["confirm_clear_all"] = False
          st.rerun()
      if st.button("Отмена"):
        st.session_state["confirm_clear_all"] = False
        st.rerun()

  for idx, item in enumerate(cases):
    rep = item["report"]
    hyp = rep.get("primary_hypothesis") or rep.get("leading_hypothesis")
    summary = (
        f"{hyp['scientific_name']} ({hyp['variant_name']})"
        if hyp
        else "Неопределённо"
    )
    with st.expander(
        f"{idx + 1}. {item['title']} — {summary} | {item['timestamp']}"
    ):
      c_img, c_info = st.columns([1, 2])
      with c_img:
        if item.get("image_b64"):
          st.image(
              base64.b64decode(item["image_b64"]),
              caption=item.get("image_name") or "Снимок",
              use_container_width=True,
          )
        else:
          st.caption("Снимок не прикреплён.")
      with c_info:
        st.write("Статус:", rep.get("status", "uncertain"))
        st.write(
            "Уровень:", _format_identification_level(rep.get("identification_level"))
        )
        st.write("Ограничения:", rep.get("limiting_factors") or ["нет"])
        if item.get("case_id") and st.button(
            "Удалить запись", key=f"del_{item['case_id']}_{idx}"
        ):
          updated = [
              c
              for c in st.session_state["saved_cases"]
              if c.get("case_id") != item["case_id"]
          ]
          if persist_cases(updated, f"Delete case {item['case_id']}"):
            st.rerun()
