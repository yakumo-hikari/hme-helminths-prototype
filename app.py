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
from hme_report import build_structured_report, render_detailed_text_report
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
  st.table([
      {
          "Код": org.get("organism_id", ""),
          "Вид": org.get("scientific_name", ""),
          "Группа": org.get("taxonomic_group", ""),
          "Стадия": org.get("diagnostic_stage", ""),
      }
      for org in kb.get("organisms", [])
  ])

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
if "show_detailed_report" not in st.session_state:
  st.session_state["show_detailed_report"] = False
if "show_tech_review" not in st.session_state:
  st.session_state["show_tech_review"] = False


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


def _format_identification_status(status_val: Optional[str]) -> str:
  return {
      "identified": "Подтверждённая идентификация (в рамках правил KB)",
      "uncertain": "Неопределённый",
      "none": "Недостаточно данных",
  }.get(status_val or "none", "Недостаточно данных")


# Раздел 1. Исследование
st.header("1. Исследование")
col_left, col_right = st.columns([1, 1.2])

with col_left:
  case_title = st.text_input(
      "Название / метка кейса",
      placeholder="Например: Кейс №18 — контроль",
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

  if st.button("Выполнить оценку", type="primary"):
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
  obs = last_run.get("inputs") or {}
  structured = build_structured_report(report, obs)
  id_status = structured["identification_status"]
  status_label = _format_identification_status(id_status)

  if id_status == "identified" and structured["confirmed_candidate"]:
    hyp = structured["confirmed_candidate"]
    st.success(
        f"1. Идентификационный статус: {status_label} — "
        f"{hyp['scientific_name']} ({hyp['variant_name']})"
    )
  else:
    st.warning(f"1. Идентификационный статус: {status_label}")
    if report.get("reason"):
      st.write(report["reason"])

  lead = structured["leading_hypothesis"]
  if lead:
    st.markdown(
        f"**2. Ведущая морфологическая гипотеза:** {lead['scientific_name']} "
        f"({lead['variant_name']}, внутренняя оценка совместимости: {lead['score']})"
    )
  elif id_status != "identified":
    st.markdown(
        "**2. Ведущая морфологическая гипотеза:** не сформирована (недостаточно данных)."
    )

  if structured["rationale"]:
    st.markdown("**3. Обоснование ведущего кандидата:**")
    for r_item in structured["rationale"]:
      st.write(f"- {r_item}")

  if structured["conflicting_evidence"]:
    st.markdown("**Конфликт характерных признаков:**")
    for ev in structured["conflicting_evidence"]:
      st.write(
          f"- {ev['scientific_name']} ({ev['organism_id']}): "
          f"characteristic={ev['confirmed_characteristic_markers']}, score={ev['score']}"
      )

  alts = structured["alternatives"]
  if alts:
    st.markdown("**4–5. Значимые альтернативные кандидаты и причины неподтверждения:**")
    for alt in alts:
      reasons = "; ".join(alt.get("reasons_not_confirmed", []))
      st.write(
          f"- **{alt['scientific_name']}** ({alt['organism_id']}, score={alt['score']}): {reasons}"
      )

  anchor = structured["confirmed_candidate"] or lead
  if anchor and anchor.get("matched_evidence"):
    st.markdown("**6. Подтверждённые диагностические признаки:**")
    for ev in anchor["matched_evidence"]:
      st.write(f"- {ev}")

  ms = structured["marker_states"]
  st.markdown("**7. Состояния признаков (разделение статусов):**")
  st.write(
      f"- Отсутствуют (`absent`): {', '.join(ms['absent']) or 'нет'}\n"
      f"- Не обнаружены (`not_detected`): {', '.join(ms['not_detected']) or 'нет'}\n"
      f"- Недоступны для оценки (`unobservable`): {', '.join(ms['unobservable']) or 'нет'}"
  )

  st.markdown("**8. Размерные свидетельства и ограничения:**")
  if structured["size_evidence"]:
    for s in structured["size_evidence"]:
      st.write(
          f"- {s['range_id']} ({s['range_type']}, источник оси: {s['measurement_origin']}): {s['status']}"
      )
  else:
    st.write("- Нет подтверждённых размерных совпадений (проверьте калибровку и ввод осей).")

  if structured["contradictions"]:
    st.markdown("**9. Противоречия:**")
    for c_msg in structured["contradictions"]:
      st.write(f"- {c_msg}")

  st.markdown("**10. Итоговые ограничения интерпретации:**")
  for lf in structured["limiting_factors"] or ["нет"]:
    st.write(f"- {lf}")
  if structured["recommend_expert_review"]:
    st.info("Требуется проверка врачом-паразитологом / экспертом.")

  act_1, act_2, act_3 = st.columns([1.2, 1.4, 1.4])
  with act_1:
    if st.button("Сохранить в историю"):
      existing_ids = {c.get("case_id") for c in st.session_state["saved_cases"]}
      if last_run["case_id"] in existing_ids:
        st.info("Этот результат уже сохранён в истории.")
      else:
        updated = st.session_state["saved_cases"] + [last_run]
        if persist_cases(updated, f"Add case {last_run['case_id']}"):
          st.success(f"Запись «{last_run['title']}» сохранена.")
  with act_2:
    if st.button("Подробный отчёт анализа"):
      st.session_state["show_detailed_report"] = not st.session_state[
          "show_detailed_report"
      ]
  with act_3:
    if st.button("Расширенный технический обзор"):
      st.session_state["show_tech_review"] = not st.session_state[
          "show_tech_review"
      ]

  if st.session_state["show_detailed_report"]:
    st.markdown("### Подробный отчёт анализа")
    st.text(render_detailed_text_report(report, obs))

  if st.session_state["show_tech_review"]:
    st.markdown("### Расширенный технический обзор")
    st.json({
        "status": report.get("status"),
        "identification_status": report.get("identification_status"),
        "identification_level": report.get("identification_level"),
        "variant_status": report.get("variant_status"),
        "conflicting_organisms": report.get("conflicting_organisms"),
        "conflicting_evidence": report.get("conflicting_evidence"),
        "alternative_candidates": report.get("alternative_candidates"),
        "modifications_detected": report.get("modifications_detected"),
        "comparator_hints": report.get("comparator_hints"),
        "candidates": report.get("candidates"),
        "llm_payload": report.get("llm_payload"),
    })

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
        st.write(
            "Статус идентификации:",
            _format_identification_status(rep.get("identification_status")),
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
