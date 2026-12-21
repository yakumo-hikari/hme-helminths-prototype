import base64
from datetime import datetime
import json
from typing import Any, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from hme_engine import evaluate_observation, load_kb
import streamlit as st

st.set_page_config(
    page_title="HME — Прототип морфологического анализа", layout="wide"
)
st.title("HME — Прототип системы морфологического анализа яиц гельминтов")
st.caption("Режим лаборанта-оператора (этап до подключения CV-модели)")

kb = load_kb("helminths_kb_v1.3.json")

MARKER_LABELS_RU: Dict[str, str] = {
    "M_BIPOLAR_PLUGS": "Биполярные пробки (bipolar_plugs)",
    "M_MAMMILLATED_COAT": (
        "Наружная бугристая оболочка (mammillated_outer_layer)"
    ),
    "M_UNILATERAL_FLATTENING": (
        "Одностороннее уплощение контура (unilateral_flattening)"
    ),
    "M_ASYMMETRICAL_OVAL": (
        "Асимметричная вытянуто-овальная форма (asymmetrical_elongated_oval_shape)"
    ),
    "M_THICK_SMOOTH_SHELL": (
        "Толстая гладкая оболочка (thick_smooth_shell)"
    ),
    "M_REFRACTILE_GRANULES": (
        "Преломляющие гранулы внутри (refractile_granules)"
    ),
    "M_HN_POLAR_FILAMENTS": (
        "Полярные нити между оболочками (polar_filaments)"
    ),
    "M_HN_DOUBLE_MEMBRANE": (
        "Двойная мембрана оболочки (double_membrane)"
    ),
    "M_HN_HEXACANTH_ONCOSPHERE": (
        "Шестикрючная онкосфера (hexacanth_oncosphere)"
    ),
}


def collect_kb_options(
    kb_data: Dict[str, Any],
) -> Tuple[List[str], List[str], List[str], List[Tuple[str, str]]]:
  shapes: List[str] = []
  thicknesses: List[str] = []
  colors: List[str] = []
  markers: List[Tuple[str, str]] = []
  seen_markers = set()

  def _add_unique(target: List[str], val: Optional[str]) -> None:
    if val and val not in target:
      target.append(val)

  for org in kb_data.get("organisms", []):
    for var in org.get("variants", []):
      shape_obj = var.get("shape") or {}
      _add_unique(shapes, shape_obj.get("description"))
      _add_unique(shapes, shape_obj.get("alternative_description"))

      shell_obj = var.get("shell") or {}
      _add_unique(thicknesses, shell_obj.get("thickness"))

      color_obj = var.get("color") or {}
      _add_unique(colors, color_obj.get("description"))
      _add_unique(colors, color_obj.get("alternative_description"))

      for m in var.get("markers", []):
        m_id = m.get("marker_id")
        if m_id and m_id not in seen_markers:
          seen_markers.add(m_id)
          label = MARKER_LABELS_RU.get(
              m_id, f"{m.get('name', m_id)} ({m_id})"
          )
          markers.append((m_id, label))

  return ([""] + shapes, [""] + thicknesses, [""] + colors, markers)


KB_SHAPES, KB_THICKNESSES, KB_COLORS, KB_MARKERS = collect_kb_options(kb)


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
      return [], None, f"Файл {cfg['path']} в ветке {cfg['branch']} не найден."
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

if not gh_cfg:
  st.info(
      "Общее облачное хранилище не настроено: добавьте `GITHUB_TOKEN` в"
      " Secrets приложения Streamlit, чтобы кейсы сохранялись между"
      " устройствами."
  )


def persist_cases(updated_cases: List[Dict[str, Any]], message: str) -> bool:
  st.session_state["saved_cases"] = updated_cases
  if not gh_cfg:
    return True
  new_sha, err = save_cases_to_github(
      gh_cfg, updated_cases, st.session_state.get("cases_sha"), message
  )
  st.session_state["cases_sha"] = new_sha
  if err:
    st.error(err)
    return False
  return True


col_left, col_right = st.columns([1, 1.2])

with col_left:
  st.subheader("1. Снимок и контроль качества (Модуль 1)")
  case_title = st.text_input(
      "Название / метка кейса (необязательно)",
      placeholder="Например: Кейс 2 — Ascaris декортицированное",
  )
  uploaded_file = st.file_uploader(
      "Загрузите микроскопический снимок (PNG/JPG)", type=["png", "jpg", "jpeg"]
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
        caption=f"Загруженный препарат: {image_name}",
        use_container_width=True,
    )

  is_focused = st.checkbox("Фокус и резкость достаточны", value=True)
  adequate_lighting = st.checkbox("Освещение и контраст достаточны", value=True)
  boundaries_visible = st.checkbox("Границы объекта чётко видны", value=True)
  internal_readable = st.checkbox("Внутренние структуры различимы", value=True)

  st.subheader("2. Калибровка и морфометрия (Модуль 2)")
  calibrated_scale = st.checkbox(
      "Масштаб откалиброван (известно соотношение мкм/px)", value=True
  )
  length_um = st.number_input(
      "Длина объекта (мкм)", min_value=0.0, max_value=300.0, value=53.0, step=1.0
  )
  width_um = st.number_input(
      "Ширина объекта (мкм)", min_value=0.0, max_value=300.0, value=23.0, step=1.0
  )

with col_right:
  st.subheader("3. Наблюдаемые признаки и маркеры")
  shape = st.selectbox("Форма объекта", KB_SHAPES)
  shell_thickness = st.selectbox("Толщина оболочки", KB_THICKNESSES)
  color = st.selectbox("Окраска", KB_COLORS)

  st.markdown("**Диагностические маркеры (выберите состояние наблюдения):**")
  states = ["not_detected", "present", "absent", "unobservable"]
  markers_input: Dict[str, str] = {}
  for m_id, label in KB_MARKERS:
    markers_input[m_id] = st.selectbox(label, states, index=0, key=f"mk_{m_id}")

  run_clicked = st.button("Запустить анализ HME", type="primary")

  if run_clicked:
    observation = {
        "quality": {
            "is_focused": is_focused,
            "adequate_lighting": adequate_lighting,
            "boundaries_visible": boundaries_visible,
            "internal_structures_readable": internal_readable,
        },
        "calibrated_scale": calibrated_scale,
        "length_um": length_um if calibrated_scale else None,
        "width_um": width_um if calibrated_scale else None,
        "shape": shape or None,
        "shell_thickness": shell_thickness or None,
        "color": color or None,
        "markers": markers_input,
    }

    report = evaluate_observation(kb, observation)
    auto_title = case_title.strip() or (
        f"Кейс #{len(st.session_state['saved_cases']) + 1}"
    )

    st.session_state["last_run"] = {
        "case_id": f"CASE_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}",
        "title": auto_title,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "image_name": image_name,
        "image_mime": image_mime,
        "image_b64": image_b64,
        "inputs": observation,
        "report": report,
    }

  last_run = st.session_state.get("last_run")
  if last_run is not None:
    report = last_run["report"]
    st.divider()
    st.subheader("Результат классификации и верификации (Модули 3 и 4)")

    if report["status"] == "uncertain":
      st.warning(f"Статус: НЕОПРЕДЕЛЁННЫЙ РЕЗУЛЬТАТ ({report['label']})")
      if report.get("reason"):
        st.write(report["reason"])
      if report.get("conflicting_organisms"):
        st.write(
            "**Конфликтующие организмы:**",
            ", ".join(report["conflicting_organisms"]),
        )
    else:
      hyp = report["primary_hypothesis"]
      v_status = report.get("variant_status", "resolved")
      st.success(
          f"Ведущая гипотеза: {hyp['scientific_name']} — {hyp['variant_name']}"
          f" (балл: {hyp['score']}, вариант: {v_status})"
      )

    if report.get("limiting_factors"):
      st.markdown("**Ограничивающие факторы и замечания верификации:**")
      for lf in report["limiting_factors"]:
        st.write(f"- {lf}")

    if st.button("Сохранить текущий кейс в журнал"):
      existing_ids = {c["case_id"] for c in st.session_state["saved_cases"]}
      if last_run["case_id"] not in existing_ids:
        updated = st.session_state["saved_cases"] + [last_run]
        if persist_cases(updated, f"Add case {last_run['case_id']}"):
          st.success(f"Кейс «{last_run['title']}» сохранён в общий журнал.")
      else:
        st.info("Этот прогон уже сохранён в журнале.")

    if report.get("candidates"):
      st.markdown("**Детальная сводка по кандидатам:**")
      for c in report["candidates"]:
        with st.expander(
            f"{c['scientific_name']} ({c['variant_name']}) — балл {c['score']}"
        ):
          st.write("**Совпадения:**", c.get("matched_evidence") or ["нет"])
          st.write("**Противоречия:**", c.get("contradictions") or ["нет"])
          st.write(
              "**Не наблюдались (unobservable):**",
              c.get("unobservable_markers") or ["нет"],
          )
          st.write(
              "**Не обнаружены (not_detected):**",
              c.get("not_detected_markers") or ["нет"],
          )
          st.write("**Источники:**", c.get("references", []))

    if report.get("llm_payload") is not None:
      with st.expander("Payload для Neuro-Judge / LLM (JSON)"):
        st.json(report["llm_payload"])

st.divider()
hdr_col, sync_col = st.columns([3, 1])
with hdr_col:
  st.subheader(f"Сохранённые кейсы ({len(st.session_state['saved_cases'])})")
with sync_col:
  if gh_cfg and st.button("Синхронизировать с GitHub"):
    loaded, file_sha, load_err = load_cases_from_github(gh_cfg)
    if load_err:
      st.error(load_err)
    else:
      st.session_state["saved_cases"] = loaded
      st.session_state["cases_sha"] = file_sha
      st.rerun()

saved_cases = st.session_state["saved_cases"]

if not saved_cases:
  st.caption(
      "Пока нет сохранённых кейсов. Проведите анализ и нажмите «Сохранить"
      " текущий кейс в журнал»."
  )
else:
  top_bar_1, top_bar_2, top_bar_3 = st.columns([2, 1.5, 1.5])

  with top_bar_1:
    selected_to_delete = st.multiselect(
        "Выберите кейсы для удаления:",
        options=[c["case_id"] for c in saved_cases],
        format_func=lambda cid: next(
            (
                f"{item['title']} [{item['timestamp']}]"
                for item in saved_cases
                if item["case_id"] == cid
            ),
            cid,
        ),
    )

  with top_bar_2:
    if st.button("Удалить выбранные", disabled=len(selected_to_delete) == 0):
      delete_set = set(selected_to_delete)
      updated = [
          c
          for c in st.session_state["saved_cases"]
          if c["case_id"] not in delete_set
      ]
      if persist_cases(updated, "Delete selected cases"):
        st.rerun()

  with top_bar_3:
    if st.button("Очистить все кейсы"):
      if persist_cases([], "Clear all saved cases"):
        st.rerun()

  export_payload = json.dumps(saved_cases, ensure_ascii=False, indent=2)
  st.download_button(
      label="Скачать журнал кейсов (JSON)",
      data=export_payload.encode("utf-8"),
      file_name=f"hme_saved_cases_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
      mime="application/json",
  )

  for idx, item in enumerate(saved_cases):
    rep = item["report"]
    inp = item["inputs"]
    status_badge = (
        "UNCERTAIN"
        if rep["status"] == "uncertain"
        else (
            f"{rep['primary_hypothesis']['scientific_name']}"
            f" ({rep['primary_hypothesis']['score']})"
        )
    )

    with st.expander(
        f"{idx + 1}. {item['title']} — {status_badge} | {item['timestamp']}"
    ):
      c_img, c_in, c_out = st.columns([1, 1.2, 1.3])

      with c_img:
        st.markdown("**Снимок препарата:**")
        if item.get("image_b64"):
          st.image(
              base64.b64decode(item["image_b64"]),
              caption=item.get("image_name") or "Прикреплённый снимок",
              use_container_width=True,
          )
        else:
          st.caption("Фотография к этому кейсу не прикреплялась.")

      with c_in:
        st.markdown("**Входные данные (Модули 1 и 2):**")
        qc = inp["quality"]
        st.write(
            "Качество: "
            f"фокус={qc['is_focused']}, свет={qc['adequate_lighting']}, "
            f"границы={qc['boundaries_visible']}, "
            f"внутр.структуры={qc['internal_structures_readable']}"
        )
        if inp["calibrated_scale"]:
          st.write(
              f"Масштаб: откалиброван | Размер: {inp['length_um']} ×"
              f" {inp['width_um']} мкм"
          )
        else:
          st.write("Масштаб: НЕ откалиброван")
        st.write(
            f"Форма: {inp['shape'] or 'не указана'} | Оболочка:"
            f" {inp['shell_thickness'] or 'не указана'} | Окраска:"
            f" {inp['color'] or 'не указана'}"
        )
        active_markers = {
            k: v for k, v in inp["markers"].items() if v != "not_detected"
        }
        st.write(
            "**Маркеры (кроме not_detected):**",
            active_markers if active_markers else "все not_detected",
        )

      with c_out:
        st.markdown("**Вывод системы (Модули 3 и 4):**")
        st.write(f"**Статус:** `{rep['status']}`")
        if rep["status"] == "uncertain":
          st.write(f"**Метка:** `{rep.get('label')}`")
          if rep.get("reason"):
            st.write(f"**Причина:** {rep['reason']}")
          if rep.get("leading_hypothesis"):
            lh = rep["leading_hypothesis"]
            st.write(
                "**Ведущая гипотеза:**"
                f" {lh['scientific_name']} ({lh['variant_name']}), балл"
                f" {lh['score']}"
            )
        else:
          ph = rep["primary_hypothesis"]
          st.write(
              "**Гипотеза:**"
              f" {ph['scientific_name']} ({ph['variant_name']}), балл"
              f" {ph['score']}"
          )
        st.write(
            "**Ограничивающие факторы:**",
            rep.get("limiting_factors") or ["нет"],
        )

      if st.button("Удалить этот кейс", key=f"del_{item['case_id']}"):
        updated = [
            c
            for c in st.session_state["saved_cases"]
            if c["case_id"] != item["case_id"]
        ]
        if persist_cases(updated, f"Delete case {item['case_id']}"):
          st.rerun()
