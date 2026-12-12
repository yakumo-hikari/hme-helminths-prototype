import streamlit as st
from hme_engine import evaluate_observation, load_kb

st.set_page_config(page_title="HME — Прототип морфологического анализа", layout="wide")
st.title("HME — Прототип системы морфологического анализа яиц гельминтов")
st.caption("Режим лаборанта-оператора (этап до подключения CV-модели)")

kb = load_kb("helminths_kb_v1.3.json")

col_left, col_right = st.columns([1, 1.2])

with col_left:
  st.subheader("1. Снимок и контроль качества (Модуль 1)")
  uploaded_file = st.file_uploader(
      "Загрузите микроскопический снимок (PNG/JPG)", type=["png", "jpg", "jpeg"]
  )
  if uploaded_file:
    st.image(uploaded_file, caption="Загруженный препарат", use_container_width=True)

  is_focused = st.checkbox("Фокус и резкость достаточны", value=True)
  adequate_lighting = st.checkbox("Освещение и контраст достаточны", value=True)
  boundaries_visible = st.checkbox("Границы объекта чётко видны", value=True)
  internal_readable = st.checkbox(
      "Внутренние структуры различимы", value=True
  )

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

  if st.button("Запустить анализ HME", type="primary"):
    observation = {
        "quality": {
            "is_focused": is_focused,
            "adequate_lighting": adequate_lighting,
            "boundaries_visible": boundaries_visible,
            "internal_structures_readable": internal_readable,
        },
        "calibrated_scale": calibrated_scale,
        "length_um": length_um,
        "width_um": width_um,
        "shape": shape or None,
        "shell_thickness": shell_thickness or None,
        "color": color or None,
        "markers": markers_input,
    }

    report = evaluate_observation(kb, observation)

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