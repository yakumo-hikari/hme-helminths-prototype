{
  "schema_version": "1.3",
  "database_scope": "Intestinal helminth egg morphology knowledge base for HME",
  "taxonomy_rules": {
    "target_organisms_only": true,
    "allowed_organism_ids": [
      "ASC_001",
      "HYM_NANA_001",
      "TRI_001",
      "ENT_001"
    ],
    "rule_summary": "Only target diagnostic helminth species belong in organisms[]. Morphological variants remain forms of their parent species; shell coat alterations are modifications, not separate taxa or variants; differential comparators and artifacts reside outside organisms[]."
  },
  "marker_significance_levels": {
    "characteristic": "Core high-value diagnostic feature when reliably observed; absence or contradiction requires careful verification.",
    "supporting": "Helpful supporting morphological feature; insufficient alone for definitive identification.",
    "contextual": "Contextual or secondary observation depending on orientation, preparation, or developmental form."
  },
  "observation_interpretation_rules": {
    "allowed_states": [
      "present",
      "absent",
      "unobservable",
      "not_detected"
    ],
    "states": {
      "present": {
        "meaning": "Feature is clearly observed and confirmed on the image.",
        "effect_on_hypothesis": "Supports hypothesis if aligned with expected marker list; triggers contradiction check if listed in contradicting_markers."
      },
      "absent": {
        "meaning": "Feature is reliably evaluated and confirmed absent (e.g., no bipolar plugs on clearly visible poles).",
        "effect_on_hypothesis": "Penalizes or flags contradiction if characteristic; supports decorticated state for mammillated coat without excluding Ascaris."
      },
      "unobservable": {
        "meaning": "Feature cannot be evaluated due to egg orientation, overlap, occlusion, focus, lighting, or resolution limits.",
        "effect_on_hypothesis": "Does NOT treat as absent and does NOT penalize hypothesis; increases uncertainty."
      },
      "not_detected": {
        "meaning": "Feature was not detected/annotated in the current feature extraction pass without confirming true absence.",
        "effect_on_hypothesis": "Treat similarly to unobservable for rule gating; avoid premature exclusion of candidate species."
      }
    },
    "size_range_rules": {
      "never_merge_across_sources": true,
      "calibrated_scale_required": true,
      "overall_size_axis_compatible": false,
      "rule_summary": "Each reported size range is stored with its own source_ids and evidence; never compute a combined min-max range across distinct references or compare uncalibrated/axis-mismatched overall_size against length or width."
    }
  },
  "uncertainty_and_abstention_policy": {
    "force_target_selection": false,
    "uncertain_label": "indeterminate_or_insufficient_evidence",
    "abstention_triggers": [
      "Image quality fails diagnostic requirements (blur, low resolution, poor illumination/contrast, obscured diagnostic structures).",
      "Missing or uncalibrated micrometer scale when size comparison is required.",
      "Key diagnostic markers are unobservable or not_detected and remaining features overlap across multiple candidates.",
      "Observed features conflict with candidate rules or match a non-target comparator/artifact better than target species."
    ],
    "required_output_on_abstention": {
      "status": "uncertain",
      "must_recommend_expert_review": true,
      "must_list_missing_or_limiting_factors": true
    }
  },
  "organisms": [
    {
      "organism_id": "ASC_001",
      "scientific_name": "Ascaris lumbricoides",
      "common_name": "Human roundworm",
      "taxonomic_group": "Nematoda",
      "diagnostic_stage": "egg",
      "requires_internal_structures_for_qc": false,
      "specimen": {
        "preferred": "stool",
        "methods": [
          "direct_wet_mount",
          "formalin_ethyl_acetate_concentration"
        ],
        "alternative_methods": [],
        "collection_notes": null,
        "evidence": [
          "CDC_ASC_001"
        ]
      },
      "variants": [
        {
          "variant_id": "ASC_001_EGG_F",
          "name": "fertilized_egg",
          "is_form_of_parent_species": true,
          "developmental_status": "fertilized",
          "shape": {
            "description": "rounded",
            "alternative_description": null,
            "diagnostic_value": "supporting",
            "evidence": [
              "CDC_ASC_001",
              "WHO_BENCH_001"
            ]
          },
          "size_ranges_um": [
            {
              "range_id": "ASC_F_WHO_2019",
              "range_type": "reference_reported_range",
              "length": {
                "min": 45,
                "max": 75
              },
              "width": {
                "min": 35,
                "max": 40
              },
              "overall_size": null,
              "unit": "micrometer",
              "source_ids": [
                "WHO_BENCH_001"
              ],
              "note": null,
              "evidence": [
                "WHO_BENCH_001"
              ]
            },
            {
              "range_id": "ASC_F_CDC_MORPH",
              "range_type": "reference_reported_range",
              "length": {
                "min": 45,
                "max": 70
              },
              "width": {
                "min": 35,
                "max": 45
              },
              "overall_size": null,
              "unit": "micrometer",
              "source_ids": [
                "CDC_MORPH_001"
              ],
              "note": null,
              "evidence": [
                "CDC_MORPH_001"
              ]
            }
          ],
          "shell": {
            "thickness": "thick",
            "surface": "mammillated",
            "outer_coat": {
              "type": "mammillated_layer",
              "default_state": "present",
              "surface": "mammillated",
              "description": null
            },
            "membranes": null,
            "evidence": [
              "CDC_ASC_001",
              "WHO_BENCH_001"
            ]
          },
          "color": {
            "description": "yellow_to_brown",
            "alternative_description": null,
            "outer_coat_note": "Outer mammillated layer is often stained brown by bile.",
            "polar_plugs_color": null,
            "evidence": [
              "CDC_ASC_001",
              "WHO_BENCH_001"
            ]
          },
          "internal_content": {
            "description": "Single cell or developing embryo",
            "contents": null,
            "developmental_state": "variable",
            "segmentation": "may_be_present_during_cleavage",
            "oncosphere_size_um": null,
            "hooklet_count": null,
            "hooklet_description": null,
            "additional_features": [],
            "evidence": [
              "CDC_ASC_001",
              "WHO_BENCH_001"
            ]
          },
          "markers": [
            {
              "marker_id": "M_MAMMILLATED_COAT",
              "name": "mammillated_outer_layer",
              "label_ru": "Наружная бугристая оболочка (mammillated_outer_layer)",
              "count": null,
              "distribution": null,
              "diagnostic_value": "supporting",
              "allowed_states": [
                "present",
                "absent",
                "unobservable",
                "not_detected"
              ],
              "modifiable_by": [
                "MOD_DECORTICATION"
              ],
              "evidence": [
                "CDC_ASC_001",
                "WHO_BENCH_001"
              ]
            }
          ],
          "contradicting_markers": [
            {
              "marker_id": "M_BIPOLAR_PLUGS",
              "name": "bipolar_plugs",
              "when_state": "present",
              "reason": "Bipolar plugs are characteristic of Trichuris-like eggs rather than Ascaris lumbricoides.",
              "evidence": [
                "CDC_TRI_001",
                "WHO_BENCH_001"
              ]
            }
          ]
        },
        {
          "variant_id": "ASC_001_EGG_U",
          "name": "unfertilized_egg",
          "is_form_of_parent_species": true,
          "developmental_status": "unfertilized",
          "shape": {
            "description": "elongated",
            "alternative_description": null,
            "diagnostic_value": "supporting",
            "evidence": [
              "CDC_ASC_001",
              "WHO_BENCH_001"
            ]
          },
          "size_ranges_um": [
            {
              "range_id": "ASC_U_WHO_2019",
              "range_type": "reference_reported_range",
              "length": {
                "min": 85,
                "max": 95
              },
              "width": {
                "min": 38,
                "max": 45
              },
              "overall_size": null,
              "unit": "micrometer",
              "source_ids": [
                "WHO_BENCH_001"
              ],
              "note": null,
              "evidence": [
                "WHO_BENCH_001"
              ]
            },
            {
              "range_id": "ASC_U_CDC_ASC",
              "range_type": "reference_reported_upper_length",
              "length": {
                "min": null,
                "max": 90
              },
              "width": null,
              "overall_size": null,
              "unit": "micrometer",
              "source_ids": [
                "CDC_ASC_001"
              ],
              "note": "CDC describes unfertilized eggs as larger than fertilized eggs, up to 90 micrometers in length; width is not stated in this description.",
              "evidence": [
                "CDC_ASC_001"
              ]
            }
          ],
          "shell": {
            "thickness": "thinner_than_fertilized_egg",
            "surface": null,
            "outer_coat": {
              "type": "mammillated_layer",
              "default_state": "variable",
              "surface": null,
              "description": "May have prominent projections or almost none."
            },
            "membranes": null,
            "evidence": [
              "CDC_ASC_001",
              "WHO_BENCH_001"
            ]
          },
          "color": {
            "description": "variable",
            "alternative_description": null,
            "outer_coat_note": "Appearance depends partly on the presence and prominence of the outer mammillated layer.",
            "polar_plugs_color": null,
            "evidence": [
              "CDC_ASC_001",
              "WHO_BENCH_001"
            ]
          },
          "internal_content": {
            "description": "Mass of refractile granules",
            "contents": "refractile_granules",
            "developmental_state": "unfertilized",
            "segmentation": null,
            "oncosphere_size_um": null,
            "hooklet_count": null,
            "hooklet_description": null,
            "additional_features": [],
            "evidence": [
              "CDC_ASC_001",
              "WHO_BENCH_001"
            ]
          },
          "markers": [
            {
              "marker_id": "M_REFRACTILE_GRANULES",
              "name": "refractile_granules",
              "label_ru": "Преломляющие гранулы внутри (refractile_granules)",
              "count": null,
              "distribution": null,
              "diagnostic_value": "supporting",
              "allowed_states": [
                "present",
                "absent",
                "unobservable",
                "not_detected"
              ],
              "modifiable_by": [],
              "evidence": [
                "CDC_ASC_001",
                "WHO_BENCH_001"
              ]
            }
          ],
          "contradicting_markers": [
            {
              "marker_id": "M_BIPOLAR_PLUGS",
              "name": "bipolar_plugs",
              "when_state": "present",
              "reason": "Bipolar plugs are not a feature of Ascaris lumbricoides eggs.",
              "evidence": [
                "CDC_TRI_001",
                "WHO_BENCH_001"
              ]
            }
          ]
        }
      ],
      "shell_coat_modifications": [
        {
          "modification_id": "MOD_DECORTICATION",
          "name": "decorticated_coat",
          "applies_to_variant_ids": [
            "ASC_001_EGG_F",
            "ASC_001_EGG_U"
          ],
          "trigger_marker_id": "M_MAMMILLATED_COAT",
          "trigger_state": "absent",
          "definition": "Loss or absence of the external mammillated layer on an Ascaris egg.",
          "is_separate_species": false,
          "is_separate_variant": false,
          "effects": {
            "mammillated_outer_layer_state": "absent",
            "color_appearance": "may_appear_lighter_or_colorless"
          },
          "interpretation": "Decortication modifies the outer shell coat of a fertilized or unfertilized Ascaris egg; it does not create a separate species or developmental stage.",
          "evidence": [
            "CDC_ASC_001",
            "WHO_BENCH_001"
          ]
        }
      ],
      "differential_comparator_refs": [
        "COMP_ASCARIS_SUUM"
      ],
      "limitations": {
        "diagnostic_method": [],
        "morphological_identification": [
          "Fertilized and unfertilized eggs have different morphological characteristics.",
          "The mammillated outer layer may be absent in decorticated eggs.",
          "No species-unique characteristic marker is defined in this KB; morphological overlap with Ascaris suum prevents confirmed species-level identification."
        ],
        "image_interpretation": [
          "Egg dimensions require a calibrated image scale.",
          "Image quality and egg orientation may affect assessment of shell and internal contents."
        ],
        "taxonomic_identification": [
          "Species-level differentiation from Ascaris suum is not reliably established by routine egg morphology."
        ]
      },
      "references": [
        "CDC_ASC_001",
        "CDC_MORPH_001",
        "WHO_BENCH_001"
      ]
    },
    {
      "organism_id": "HYM_NANA_001",
      "scientific_name": "Hymenolepis nana",
      "common_name": "Dwarf tapeworm",
      "taxonomic_group": "Cestoda",
      "diagnostic_stage": "egg",
      "requires_internal_structures_for_qc": true,
      "specimen": {
        "preferred": "stool",
        "methods": [
          "direct_wet_mount",
          "formalin_ethyl_acetate_concentration"
        ],
        "alternative_methods": [],
        "collection_notes": "Concentration methods and repeated stool examinations increase the likelihood of detecting light infections.",
        "evidence": [
          "CDC_HYM_001"
        ]
      },
      "variants": [
        {
          "variant_id": "HYM_NANA_001_EGG",
          "name": "embryonated_egg",
          "is_form_of_parent_species": true,
          "developmental_status": "embryonated_when_passed_in_stool",
          "shape": {
            "description": "oval",
            "alternative_description": "round_to_nearly_round",
            "diagnostic_value": "supporting",
            "evidence": [
              "CDC_HYM_001",
              "CDC_MORPH_001",
              "WHO_SANPARA_001"
            ]
          },
          "size_ranges_um": [
            {
              "range_id": "HYM_NANA_CDC_MORPH_001",
              "range_type": "reference_reported_range",
              "length": {
                "min": 40,
                "max": 60
              },
              "width": {
                "min": 30,
                "max": 50
              },
              "overall_size": null,
              "unit": "micrometer",
              "source_ids": [
                "CDC_MORPH_001"
              ],
              "note": "CDC morphological comparison reports a typical measurement of 47 x 37 micrometers and a range of 40-60 x 30-50 micrometers.",
              "evidence": [
                "CDC_MORPH_001"
              ]
            },
            {
              "range_id": "HYM_NANA_CDC_DPDX_SIZE",
              "range_type": "reference_reported_range",
              "length": null,
              "width": null,
              "overall_size": {
                "min": 30,
                "max": 50
              },
              "unit": "micrometer",
              "source_ids": [
                "CDC_HYM_001"
              ],
              "note": "CDC reports an overall size range of 30-50 micrometers without specifying separate length and width axes.",
              "evidence": [
                "CDC_HYM_001"
              ]
            },
            {
              "range_id": "HYM_NANA_WHO_2004_SIZE",
              "range_type": "reference_reported_range",
              "length": null,
              "width": null,
              "overall_size": {
                "min": 30,
                "max": 44
              },
              "unit": "micrometer",
              "source_ids": [
                "WHO_SANPARA_001"
              ],
              "note": "WHO Integrated Guide to Sanitary Parasitology reports 30-44 micrometers without specifying separate length and width axes.",
              "evidence": [
                "WHO_SANPARA_001"
              ]
            }
          ],
          "shell": {
            "thickness": "not_quantified_in_sources",
            "surface": "smooth",
            "outer_coat": null,
            "membranes": {
              "count": 2,
              "outer_membrane": {
                "description": "Thin outer membrane."
              },
              "inner_membrane": {
                "description": "Inner membrane with two polar thickenings or knobs."
              },
              "intermembrane_space": {
                "description": "Space between the two membranes containing polar filaments and, in some descriptions, granules."
              }
            },
            "evidence": [
              "CDC_HYM_001",
              "CDC_MORPH_001",
              "WHO_SANPARA_001",
              "HN_FINE_001"
            ]
          },
          "color": {
            "description": "colorless_to_almost_transparent",
            "alternative_description": "very_pale_grey",
            "outer_coat_note": null,
            "polar_plugs_color": null,
            "evidence": [
              "CDC_MORPH_001",
              "WHO_SANPARA_001"
            ]
          },
          "internal_content": {
            "description": "Hexacanth oncosphere containing six embryonic hooklets.",
            "contents": "hexacanth_oncosphere",
            "developmental_state": "embryonated",
            "segmentation": null,
            "oncosphere_size_um": {
              "length": {
                "min": 24,
                "max": 30
              },
              "width": {
                "min": 16,
                "max": 25
              },
              "source_ids": [
                "WHO_SANPARA_001"
              ]
            },
            "hooklet_count": 6,
            "hooklet_description": "Six refractile hooklets, described as arranged in a fan-like pattern.",
            "additional_features": [
              "Central granules may be visible."
            ],
            "evidence": [
              "CDC_HYM_001",
              "CDC_MORPH_001",
              "WHO_SANPARA_001"
            ]
          },
          "markers": [
            {
              "marker_id": "M_HN_POLAR_FILAMENTS",
              "name": "polar_filaments",
              "label_ru": "Полярные нити между оболочками (polar_filaments)",
              "count": "4_to_8",
              "distribution": "arising_from_two_opposite_polar_regions_and_extending_between_membranes",
              "diagnostic_value": "characteristic",
              "allowed_states": [
                "present",
                "absent",
                "unobservable",
                "not_detected"
              ],
              "modifiable_by": [],
              "evidence": [
                "CDC_HYM_001",
                "CDC_MORPH_001",
                "HN_FINE_001"
              ]
            },
            {
              "marker_id": "M_HN_DOUBLE_MEMBRANE",
              "name": "double_membrane",
              "label_ru": "Двойная мембрана оболочки (double_membrane)",
              "count": 2,
              "distribution": null,
              "diagnostic_value": "supporting",
              "allowed_states": [
                "present",
                "absent",
                "unobservable",
                "not_detected"
              ],
              "modifiable_by": [],
              "evidence": [
                "CDC_MORPH_001",
                "WHO_SANPARA_001"
              ]
            },
            {
              "marker_id": "M_HN_HEXACANTH_ONCOSPHERE",
              "name": "hexacanth_oncosphere",
              "label_ru": "Шестикрючная онкосфера (hexacanth_oncosphere)",
              "count": null,
              "distribution": null,
              "diagnostic_value": "supporting",
              "allowed_states": [
                "present",
                "absent",
                "unobservable",
                "not_detected"
              ],
              "modifiable_by": [],
              "evidence": [
                "CDC_HYM_001",
                "CDC_MORPH_001"
              ]
            }
          ],
          "contradicting_markers": []
        }
      ],
      "shell_coat_modifications": [],
      "differential_comparator_refs": [
        "COMP_HYMENOLEPIS_DIMINUTA",
        "COMP_TAENIA_SPP",
        "COMP_DIPYLIDIUM_CANINUM"
      ],
      "limitations": {
        "diagnostic_method": [
          "Diagnosis depends on demonstration of eggs in stool specimens.",
          "Concentration techniques and repeated stool examinations increase the likelihood of detecting light infections."
        ],
        "morphological_identification": [
          "Egg size ranges differ between published sources and must remain source-specific.",
          "The six-hooked oncosphere is not specific to Hymenolepis nana.",
          "Polar filaments are the most useful differential morphological feature.",
          "Hymenolepis diminuta eggs also contain a six-hooked oncosphere but lack polar filaments."
        ],
        "image_interpretation": [
          "Polar filaments may be difficult to visualize when the intermembrane space is poorly resolved.",
          "The absence of visible filaments must not be interpreted as true absence unless the relevant structures are adequately visualized.",
          "Hooklets may not all be visible in a single focal plane.",
          "Low resolution and poor contrast can prevent reliable assessment of the inner membrane and polar structures.",
          "CDC documents distortion of eggs in zinc PVA-preserved trichrome preparations; such images should not be treated as ideal morphology references."
        ],
        "taxonomic_identification": [
          "Hymenolepis nana var. fraterna is described as morphologically identical to H. nana and cannot be distinguished by egg morphology alone.",
          "Morphological identification of the egg should not be used to establish the host origin of morphologically identical forms."
        ]
      },
      "references": [
        "CDC_HYM_001",
        "CDC_MORPH_001",
        "WHO_SANPARA_001",
        "HN_FINE_001"
      ]
    },
    {
      "organism_id": "TRI_001",
      "scientific_name": "Trichuris trichiura",
      "common_name": "Human whipworm",
      "taxonomic_group": "Nematoda",
      "diagnostic_stage": "egg",
      "requires_internal_structures_for_qc": false,
      "specimen": {
        "preferred": "stool",
        "methods": [
          "direct_wet_mount",
          "concentration_methods"
        ],
        "alternative_methods": [],
        "collection_notes": null,
        "evidence": [
          "CDC_TRI_001"
        ]
      },
      "variants": [
        {
          "variant_id": "TRI_001_EGG",
          "name": "unembryonated_egg",
          "is_form_of_parent_species": true,
          "developmental_status": "unembryonated_when_passed_in_stool",
          "shape": {
            "description": "barrel_shaped",
            "alternative_description": "lemon_shaped",
            "diagnostic_value": "supporting",
            "evidence": [
              "CDC_TRI_001",
              "WHO_BENCH_001"
            ]
          },
          "size_ranges_um": [
            {
              "range_id": "TRI_TYPICAL_CDC_WHO",
              "range_type": "typical_range",
              "length": {
                "min": 50,
                "max": 55
              },
              "width": {
                "min": 20,
                "max": 25
              },
              "overall_size": null,
              "unit": "micrometer",
              "source_ids": [
                "CDC_TRI_001",
                "WHO_BENCH_001"
              ],
              "note": null,
              "evidence": [
                "CDC_TRI_001",
                "WHO_BENCH_001"
              ]
            },
            {
              "range_id": "TRI_EXTENDED_CDC_MORPH",
              "range_type": "extended_reported_range",
              "length": {
                "min": 49,
                "max": 65
              },
              "width": {
                "min": 20,
                "max": 29
              },
              "overall_size": null,
              "unit": "micrometer",
              "source_ids": [
                "CDC_MORPH_001"
              ],
              "note": "Keep extended reported range separate from typical range.",
              "evidence": [
                "CDC_MORPH_001"
              ]
            }
          ],
          "shell": {
            "thickness": "thick",
            "surface": "smooth",
            "outer_coat": null,
            "membranes": null,
            "evidence": [
              "CDC_TRI_001",
              "WHO_BENCH_001"
            ]
          },
          "color": {
            "description": "yellow_to_brown",
            "alternative_description": null,
            "outer_coat_note": null,
            "polar_plugs_color": "colorless",
            "evidence": [
              "CDC_TRI_001",
              "WHO_BENCH_001"
            ]
          },
          "internal_content": {
            "description": "Unembryonated egg contents",
            "contents": null,
            "developmental_state": "unembryonated",
            "segmentation": null,
            "oncosphere_size_um": null,
            "hooklet_count": null,
            "hooklet_description": null,
            "additional_features": [],
            "evidence": [
              "CDC_TRI_001",
              "WHO_BENCH_001"
            ]
          },
          "markers": [
            {
              "marker_id": "M_BIPOLAR_PLUGS",
              "name": "bipolar_plugs",
              "label_ru": "Биполярные пробки (bipolar_plugs)",
              "count": 2,
              "distribution": "one_at_each_opposite_pole",
              "diagnostic_value": "characteristic",
              "allowed_states": [
                "present",
                "absent",
                "unobservable",
                "not_detected"
              ],
              "modifiable_by": [],
              "evidence": [
                "CDC_TRI_001",
                "WHO_BENCH_001"
              ]
            },
            {
              "marker_id": "M_THICK_SMOOTH_SHELL",
              "name": "thick_smooth_shell",
              "label_ru": "Толстая гладкая оболочка (thick_smooth_shell)",
              "count": null,
              "distribution": null,
              "diagnostic_value": "supporting",
              "allowed_states": [
                "present",
                "absent",
                "unobservable",
                "not_detected"
              ],
              "modifiable_by": [],
              "evidence": [
                "CDC_TRI_001",
                "WHO_BENCH_001"
              ]
            }
          ],
          "contradicting_markers": []
        }
      ],
      "shell_coat_modifications": [],
      "differential_comparator_refs": [
        "COMP_CAPILLARIA_PHILIPPINENSIS",
        "COMP_CAPILLARIA_AEROPHILA"
      ],
      "limitations": {
        "diagnostic_method": [],
        "morphological_identification": [
          "Egg dimensions alone are insufficient for definitive identification.",
          "Atypical egg morphology is documented.",
          "Morphological identification should consider the combined pattern of shape, shell and polar structures."
        ],
        "image_interpretation": [
          "Egg orientation can affect visualization of polar plugs."
        ],
        "taxonomic_identification": []
      },
      "references": [
        "CDC_TRI_001",
        "CDC_MORPH_001",
        "WHO_BENCH_001",
        "CDC_CAP_001"
      ]
    },
    {
      "organism_id": "ENT_001",
      "scientific_name": "Enterobius vermicularis",
      "common_name": "Human pinworm",
      "taxonomic_group": "Nematoda",
      "diagnostic_stage": "egg",
      "requires_internal_structures_for_qc": false,
      "specimen": {
        "preferred": "perianal_tape_preparation",
        "methods": [
          "cellulose_tape_test"
        ],
        "alternative_methods": [
          "anal_swab",
          "stool_microscopy"
        ],
        "collection_notes": "Transparent cellulose tape applied to perianal skin in the morning before defecation and washing.",
        "evidence": [
          "CDC_ENT_001"
        ]
      },
      "variants": [
        {
          "variant_id": "ENT_001_EGG",
          "name": "typical_egg",
          "is_form_of_parent_species": true,
          "developmental_status": "usually_partially_embryonated_when_shed",
          "shape": {
            "description": "elongated_to_oval",
            "alternative_description": null,
            "diagnostic_value": "characteristic",
            "evidence": [
              "CDC_ENT_001",
              "CDC_MORPH_001"
            ]
          },
          "contour": {
            "flattened_side": "one_side",
            "opposite_side": "convex",
            "diagnostic_value": "characteristic",
            "evidence": [
              "CDC_ENT_001",
              "CDC_MORPH_001"
            ]
          },
          "size_ranges_um": [
            {
              "range_id": "ENT_TYPICAL_CDC_ENT",
              "range_type": "typical_range",
              "length": {
                "min": 50,
                "max": 60
              },
              "width": {
                "min": 20,
                "max": 30
              },
              "overall_size": null,
              "unit": "micrometer",
              "source_ids": [
                "CDC_ENT_001"
              ],
              "note": null,
              "evidence": [
                "CDC_ENT_001"
              ]
            },
            {
              "range_id": "ENT_WIDTH_CDC_MORPH",
              "range_type": "reference_reported_width_range",
              "length": null,
              "width": {
                "min": 20,
                "max": 32
              },
              "overall_size": null,
              "unit": "micrometer",
              "source_ids": [
                "CDC_MORPH_001"
              ],
              "note": "CDC morphological comparison reports width range up to 32 micrometers; keep separate from typical range.",
              "evidence": [
                "CDC_MORPH_001"
              ]
            }
          ],
          "shell": {
            "thickness": "thin",
            "transparency": "transparent",
            "surface": "smooth",
            "outer_coat": null,
            "membranes": null,
            "evidence": [
              "CDC_ENT_001",
              "CDC_MORPH_001"
            ]
          },
          "color": {
            "description": "colorless_or_transparent",
            "alternative_description": null,
            "outer_coat_note": null,
            "polar_plugs_color": null,
            "evidence": [
              "CDC_ENT_001",
              "CDC_MORPH_001"
            ]
          },
          "internal_content": {
            "description": "Embryonic contents may be visible.",
            "contents": null,
            "developmental_state": "usually_partially_embryonated",
            "segmentation": null,
            "oncosphere_size_um": null,
            "hooklet_count": null,
            "hooklet_description": null,
            "additional_morphology": "CDC morphological comparison describes a C-shaped or tadpole-like embryo; do not require when image quality or orientation prevents assessment.",
            "additional_features": [],
            "evidence": [
              "CDC_ENT_001",
              "CDC_MORPH_001"
            ]
          },
          "markers": [
            {
              "marker_id": "M_UNILATERAL_FLATTENING",
              "name": "unilateral_flattening",
              "label_ru": "Одностороннее уплощение контура (unilateral_flattening)",
              "count": null,
              "distribution": null,
              "diagnostic_value": "characteristic",
              "allowed_states": [
                "present",
                "absent",
                "unobservable",
                "not_detected"
              ],
              "modifiable_by": [],
              "evidence": [
                "CDC_ENT_001",
                "CDC_MORPH_001"
              ]
            },
            {
              "marker_id": "M_ASYMMETRICAL_OVAL",
              "name": "asymmetrical_elongated_oval_shape",
              "label_ru": "Асимметричная вытянуто-овальная форма (asymmetrical_elongated_oval_shape)",
              "count": null,
              "distribution": null,
              "diagnostic_value": "supporting",
              "allowed_states": [
                "present",
                "absent",
                "unobservable",
                "not_detected"
              ],
              "modifiable_by": [],
              "evidence": [
                "CDC_ENT_001",
                "CDC_MORPH_001"
              ]
            }
          ],
          "contradicting_markers": []
        }
      ],
      "shell_coat_modifications": [],
      "differential_comparator_refs": [],
      "limitations": {
        "diagnostic_method": [
          "Perianal cellulose tape preparation is the method of choice.",
          "Eggs may be found in stool but are detected less frequently than in perianal material.",
          "A negative stool microscopy result does not exclude enterobiasis.",
          "Collection should occur in the morning before defecation and washing."
        ],
        "morphological_identification": [],
        "image_interpretation": [
          "Egg orientation can affect visualization of the flattened side.",
          "Poor image quality can prevent reliable assessment of contour.",
          "A partially obscured egg should not automatically be classified as lacking unilateral flattening."
        ],
        "taxonomic_identification": []
      },
      "references": [
        "CDC_ENT_001",
        "CDC_MORPH_001"
      ]
    }
  ],
  "differential_comparisons": {
    "is_target_species": false,
    "comparators": [
      {
        "comparator_id": "COMP_ASCARIS_SUUM",
        "scientific_name": "Ascaris suum",
        "comparator_type": "closely_related_species",
        "compared_against_organism_id": "ASC_001",
        "distinguishing_features": [
          "Egg morphology may overlap with Ascaris lumbricoides.",
          "Routine egg morphology does not reliably establish species identity."
        ],
        "interpretation": "Do not assign species-level certainty from egg morphology alone.",
        "evidence": [
          "CDC_ASC_001"
        ]
      },
      {
        "comparator_id": "COMP_HYMENOLEPIS_DIMINUTA",
        "scientific_name": "Hymenolepis diminuta",
        "comparator_type": "differential_morphological_comparator",
        "compared_against_organism_id": "HYM_NANA_001",
        "size_ranges_um": [
          {
            "range_id": "HYM_DIM_CDC_MORPH",
            "range_type": "reference_reported_range",
            "length": {
              "min": 70,
              "max": 86
            },
            "width": {
              "min": 60,
              "max": 80
            },
            "unit": "micrometer",
            "source_ids": [
              "CDC_MORPH_001"
            ],
            "evidence": [
              "CDC_MORPH_001"
            ]
          }
        ],
        "distinguishing_features": [
          "Larger than typical Hymenolepis nana egg.",
          "Outer membrane is striated.",
          "Inner membrane is thin.",
          "Six-hooked oncosphere is present.",
          "Polar filaments are absent.",
          "Polar structures are rudimentary."
        ],
        "interpretation": "The absence of polar filaments and larger egg dimensions support Hymenolepis diminuta when the relevant structures are adequately observable.",
        "evidence": [
          "CDC_HYM_001",
          "CDC_MORPH_001"
        ]
      },
      {
        "comparator_id": "COMP_TAENIA_SPP",
        "scientific_name": "Taenia spp.",
        "comparator_type": "differential_morphological_comparator",
        "compared_against_organism_id": "HYM_NANA_001",
        "distinguishing_features": [
          "Spherical egg.",
          "Thick radially striated embryophore.",
          "Six-hooked oncosphere.",
          "Polar filaments are not described as a characteristic feature.",
          "Eggs of Taenia solium and Taenia saginata are morphologically indistinguishable."
        ],
        "interpretation": "Radially striated embryophore and absence of characteristic Hymenolepis polar filaments support Taenia spp. identification.",
        "evidence": [
          "CDC_MORPH_001",
          "WHO_SANPARA_001"
        ]
      },
      {
        "comparator_id": "COMP_DIPYLIDIUM_CANINUM",
        "scientific_name": "Dipylidium caninum",
        "comparator_type": "differential_morphological_comparator",
        "compared_against_organism_id": "HYM_NANA_001",
        "size_ranges_um": [
          {
            "range_id": "DIP_CAN_CDC_MORPH",
            "range_type": "reference_reported_range",
            "length": {
              "min": 31,
              "max": 50
            },
            "width": {
              "min": 27,
              "max": 48
            },
            "unit": "micrometer",
            "source_ids": [
              "CDC_MORPH_001"
            ],
            "evidence": [
              "CDC_MORPH_001"
            ]
          }
        ],
        "distinguishing_features": [
          "Eggs are commonly enclosed in egg packets.",
          "Multiple eggs may be present within one capsule.",
          "Six-hooked oncosphere is present.",
          "Individual eggs may be released when egg packets rupture."
        ],
        "interpretation": "The presence of multiple eggs enclosed in a common capsule is an important distinguishing feature.",
        "evidence": [
          "CDC_MORPH_001"
        ]
      },
      {
        "comparator_id": "COMP_CAPILLARIA_PHILIPPINENSIS",
        "scientific_name": "Capillaria philippinensis",
        "comparator_type": "differential_morphological_comparator",
        "compared_against_organism_id": "TRI_001",
        "size_ranges_um": [
          {
            "range_id": "CAP_PHIL_CDC",
            "range_type": "reference_reported_range",
            "length": {
              "min": 35,
              "max": 45
            },
            "width": {
              "min": 20,
              "max": 25
            },
            "unit": "micrometer",
            "source_ids": [
              "CDC_CAP_001"
            ],
            "evidence": [
              "CDC_CAP_001"
            ]
          }
        ],
        "distinguishing_features": [
          "Smaller egg than typical Trichuris trichiura egg.",
          "Striated shell.",
          "Two flat polar prominences.",
          "Unembryonated when passed in feces."
        ],
        "evidence": [
          "CDC_CAP_001",
          "WHO_BENCH_001"
        ]
      },
      {
        "comparator_id": "COMP_CAPILLARIA_AEROPHILA",
        "scientific_name": "Capillaria aerophila",
        "comparator_type": "differential_morphological_comparator",
        "compared_against_organism_id": "TRI_001",
        "size_ranges_um": [
          {
            "range_id": "CAP_AERO_WHO",
            "range_type": "reference_reported_range",
            "length": {
              "min": 59,
              "max": 80
            },
            "width": {
              "min": 30,
              "max": 40
            },
            "unit": "micrometer",
            "source_ids": [
              "WHO_BENCH_001"
            ],
            "evidence": [
              "WHO_BENCH_001"
            ]
          }
        ],
        "distinguishing_features": [
          "Larger egg than typical Trichuris trichiura egg.",
          "Greyish coloration.",
          "Thin shell.",
          "Poorly evident bipolar prominences."
        ],
        "note": "Included as a morphological comparison, not as a typical intestinal helminth.",
        "evidence": [
          "WHO_BENCH_001"
        ]
      }
    ],
    "artifacts_and_non_parasitic_objects": [
      {
        "artifact_id": "ART_GENERIC_MIMIC",
        "category": "non_target_or_artifact",
        "handling_rule": "Do not force-match artifacts, debris, plant fibers, or ambiguous objects to ASC_001, HYM_NANA_001, TRI_001, or ENT_001; mark result as uncertain or non-target and recommend expert review.",
        "evidence": []
      }
    ]
  },
  "source_registry": {
    "CDC_ASC_001": {
      "organization": "Centers for Disease Control and Prevention",
      "title": "DPDx - Ascariasis",
      "url": "https://www.cdc.gov/dpdx/ascariasis/"
    },
    "CDC_HYM_001": {
      "organization": "Centers for Disease Control and Prevention",
      "title": "DPDx - Hymenolepiasis",
      "url": "https://www.cdc.gov/dpdx/hymenolepiasis/index.html"
    },
    "CDC_TRI_001": {
      "organization": "Centers for Disease Control and Prevention",
      "title": "DPDx - Trichuriasis",
      "url": "https://www.cdc.gov/dpdx/trichuriasis/"
    },
    "CDC_ENT_001": {
      "organization": "Centers for Disease Control and Prevention",
      "title": "DPDx - Enterobiasis",
      "url": "https://www.cdc.gov/dpdx/enterobiasis/"
    },
    "CDC_MORPH_001": {
      "organization": "Centers for Disease Control and Prevention",
      "title": "DPDx - Morphological Comparison of Intestinal Parasites",
      "url": "https://www.cdc.gov/dpdx/diagnosticProcedures/stool/morphcomp.html"
    },
    "CDC_CAP_001": {
      "organization": "Centers for Disease Control and Prevention",
      "title": "DPDx - Intestinal Capillariasis",
      "url": "https://www.cdc.gov/dpdx/intestinalCapillariasis/"
    },
    "WHO_BENCH_001": {
      "organization": "World Health Organization",
      "title": "Bench Aids for the Diagnosis of Intestinal Parasites, 2nd edition",
      "year": 2019,
      "url": "https://www.who.int/publications/i/item/9789241515344"
    },
    "WHO_SANPARA_001": {
      "organization": "World Health Organization, Regional Office for the Eastern Mediterranean",
      "title": "Integrated Guide to Sanitary Parasitology",
      "year": 2004,
      "url": "https://iris.who.int/bitstream/handle/10665/116408/dsa606.pdf"
    },
    "HN_FINE_001": {
      "organization": "Cambridge University Press",
      "authors": [
        "I. Fairweather",
        "L. T. Threadgold"
      ],
      "title": "Hymenolepis nana: the fine structure of the embryonic envelopes",
      "journal": "Parasitology",
      "year": 1981,
      "volume": 82,
      "issue": 3,
      "pages": "429-443",
      "doi": "10.1017/S0031182000066968",
      "url": "https://doi.org/10.1017/S0031182000066968"
    }
  }
}
