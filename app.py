import base64
import json
from datetime import datetime
import streamlit as st
from hme_engine import evaluate_observation, load_kb

st.set_page_config(
    page_title="HME — Прототип морфологического анализа", layout="wide"
)
st.title("HME — Прототип системы морфологического анализа яиц гельминтов")
st.caption("Режим лаборанта-оператора (этап до подключения CV-модели)")

kb = load_kb("helminths_kb_v1.3.json")

if "saved_cases" not in st.session_state:
  st.session_state["saved_cases"] = []
if "last_run" not in st.session_state:
  st.session_state["last_run"] = None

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
  shape = st.selectbox(
      "Форма объекта",
      ["", "rounded", "elongated", "barrel_shaped", "elongated_to_oval"],
  )
  shell_thickness = st.selectbox(
      "Толщина оболочки",
      ["", "thick", "thinner_than_fertilized_egg", "thin"],
  )
  color = st.selectbox(
      "Окраска",
      ["", "yellow_to_brown", "variable", "colorless_or_transparent"],
  )

  st.markdown("**Диагностические маркеры (выберите состояние наблюдения):**")
  states = ["not_detected", "present", "absent", "unobservable"]
  markers_input = {
      "M_BIPOLAR_PLUGS": st.selectbox(
          "Биполярные пробки (bipolar_plugs)", states, index=0
      ),
      "M_MAMMILLATED_COAT": st.selectbox(
          "Наружная бугристая оболочка (mammillated_outer_layer)", states, index=0
      ),
      "M_UNILATERAL_FLATTENING": st.selectbox(
          "Одностороннее уплощение контура (unilateral_flattening)",
          states,
          index=0,
      ),
      "M_ASYMMETRICAL_OVAL": st.selectbox(
          "Асимметричная вытянуто-овальная форма (asymmetrical_elongated_oval_shape)",
          states,
          index=0,
      ),
      "M_THICK_SHELL": st.selectbox(
          "Толстая оболочка (thick_shell)", states, index=0
      ),
      "M_THICK_SMOOTH_SHELL": st.selectbox(
          "Толстая гладкая оболочка (thick_smooth_shell)", states, index=0
      ),
      "M_BARREL_SHAPE": st.selectbox(
          "Бочонковидная форма (barrel_shaped_morphology)", states, index=0
      ),
      "M_REFRACTILE_GRANULES": st.selectbox(
          "Преломляющие гранулы внутри (refractile_granules)", states, index=0
      ),
      "M_ELONGATED_SHAPE": st.selectbox(
          "Вытянутая форма (elongated_shape)", states, index=0
      ),
      "M_TRANSPARENT_APPEARANCE": st.selectbox(
          "Прозрачность оболочки (transparent_appearance)", states, index=0
      ),
  }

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
      if "reason" in report:
        st.write(report["reason"])
    else:
      hyp = report["primary_hypothesis"]
      st.success(
          f"Ведущая гипотеза: {hyp['scientific_name']} — {hyp['variant_name']}"
          f" (балл: {hyp['score']})"
      )

    if report.get("limiting_factors"):
      st.markdown("**Ограничивающие факторы и замечания верификации:**")
      for lf in report["limiting_factors"]:
        st.write(f"- {lf}")

    if st.button("Сохранить текущий кейс в журнал"):
      # Избегаем дубля при повторном клике на тот же прогон
      existing_ids = {c["case_id"] for c in st.session_state["saved_cases"]}
      if last_run["case_id"] not in existing_ids:
        st.session_state["saved_cases"].append(last_run)
        st.success(f"Кейс «{last_run['title']}» сохранён в журнал.")
      else:
        st.info("Этот прогон уже сохранён в журнале.")

    if report.get("candidates"):
      st.markdown("**Детальная сводка по кандидатам:**")
      for c in report["candidates"]:
        with st.expander(
            f"{c['scientific_name']} ({c['variant_name']}) — балл {c['score']}"
        ):
          st.write("**Совпадения:**", c["matched_evidence"] or ["нет"])
          st.write("**Противоречия:**", c["contradictions"] or ["нет"])
          st.write(
              "**Не наблюдались:**", c["unobservable_markers"] or ["нет"]
          )
          st.write("**Источники:**", c["references"])

# Блок сохранённых кейсов и выборочной очистки
st.divider()
st.subheader(
    f"Сохранённые кейсы ({len(st.session_state['saved_cases'])})"
)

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
      st.session_state["saved_cases"] = [
          c for c in st.session_state["saved_cases"] if c["case_id"] not in delete_set
      ]
      st.rerun()

  with top_bar_3:
    if st.button("Очистить все кейсы"):
      st.session_state["saved_cases"] = []
      st.rerun()

  # Экспорт журнала в JSON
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
        else f"{rep['primary_hypothesis']['scientific_name']} ({rep['primary_hypothesis']['score']})"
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
        st.session_state["saved_cases"] = [
            c
            for c in st.session_state["saved_cases"]
            if c["case_id"] != item["case_id"]
        ]
        st.rerun()
