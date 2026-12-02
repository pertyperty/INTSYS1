"""Synthetic retrieval cases: no private source wording or expected real answers."""

from sandig.local_rag import DocumentSpec, rank_local_passages, source_query


def document(source_id, title, *, worksheet=False):
    return DocumentSpec(source_id=source_id, title=title, publisher='Synthetic publisher', version='v1',
                        file=source_id + '.md', source_type='worksheet' if worksheet else 'document')


def record(source, ordinal, text, *, page=1, section=''):
    return {'id': f'{source.source_id}:{ordinal}', 'passage': text,
            'metadata': {'source_id': source.source_id, 'title': source.title,
                         'page': page or 0, 'section': section, 'source_type': source.source_type}}


def test_explicit_source_removes_title_words_and_lexical_evidence_beats_dense_cover():
    source = document('aurora-recovery-plan', 'Aurora Recovery Plan')
    other = document('meadow-response-plan', 'Meadow Response Plan')
    records = [
        record(source, 0, 'Aurora Recovery Plan 2025', page=1),
        record(source, 1, 'The four operational areas are prevention, readiness, response, and restoration.', page=20),
        record(other, 0, 'Operational areas operational areas operational areas: unrelated synthetic material.', page=6),
    ]
    question = 'According to the Aurora Recovery Plan, what are its four operational areas?'
    hard, _, topic = source_query(question, [source, other])
    assert hard == {source.source_id}
    assert not set(topic) & {'aurora', 'recovery', 'plan'}
    ranked = rank_local_passages(question, records, {'aurora-recovery-plan:0': 0.0,
                                                     'aurora-recovery-plan:1': 0.92,
                                                     'meadow-response-plan:0': 0.01}, [source, other], 4, 0.55)
    assert ranked[0]['metadata']['page'] == 20
    assert {item['metadata']['source_id'] for item in ranked} == {source.source_id}


def test_generic_purpose_question_matches_goals_without_predefined_document_answers():
    source = document('delta-storm-plan', 'Delta Storm Plan')
    records = [record(source, 0, 'Delta Storm Plan 2025', page=1),
               record(source, 1, 'Our goal is to coordinate the synthetic village practice and share responsibilities.', page=9)]
    ranked = rank_local_passages('What is the purpose of the Delta Storm Plan?', records,
                                {'delta-storm-plan:0': 0.0}, [source], 2, 0.55)
    assert ranked[0]['metadata']['page'] == 9


def test_source_acronym_and_common_abbreviations_are_inferred_from_metadata():
    earthquake = document('ridge-earthquake-plan', 'Contingency Plan for Earthquake')
    rain = document('ridge-weather-plan', 'Contingency Plan for Hydrometeorological Hazards')
    hard, _, topic = source_query('What is the purpose of CP EQ?', [earthquake, rain])
    assert hard == {earthquake.source_id} and topic == ['purpose']
    hard, _, topic = source_query('What are the camp responsibilities in CP HH?', [earthquake, rain])
    assert hard == {rain.source_id} and 'camp' in topic and 'responsibility' in topic
    acronym = document('ridge-urm-plan', 'Urban Risk Management Plan')
    hard, _, _ = source_query('URM goals', [acronym, earthquake])
    assert hard == {acronym.source_id}


def test_ambiguous_topic_does_not_hard_filter_other_potential_sources():
    earthquake = document('ridge-earthquake-guide', 'Earthquake Guide')
    flood = document('ridge-flood-guide', 'Flood Guide')
    hard, soft, topic = source_query('How should we prepare for an earthquake?', [earthquake, flood])
    assert not hard and earthquake.source_id in soft and 'earthquake' in topic


def test_topic_word_in_another_title_does_not_add_an_unrequested_source():
    weather = document('ridge-weather-plan', 'Contingency Plan for Hydrometeorological Hazards')
    management = document('ridge-local-plan', 'Local Risk Reduction and Management Plan')
    hard, _, topic = source_query('Who leads camp coordination and camp management in the hydrometeorological contingency plan?',
                                  [weather, management])
    assert hard == {weather.source_id} and 'management' in topic


def test_unique_title_combination_survives_adding_an_overlapping_guide():
    earthquake = document('ridge-earthquake-plan', 'Contingency Plan for Earthquake')
    rain = document('ridge-weather-plan', 'Contingency Plan for Hydrometeorological Hazards')
    guide = document('ridge-family-guide', 'Family Earthquake Safety Guide')
    question = 'What is the purpose of the earthquake contingency plan?'
    for sources in ([earthquake, rain], [earthquake, rain, guide]):
        hard, _, topic = source_query(question, sources)
        assert hard == {earthquake.source_id}
        assert topic == ['purpose']
    records = [record(earthquake, 0, 'The goal is to coordinate the synthetic practice team.', page=6),
               record(rain, 0, 'The goal of the weather exercise is unrelated.', page=8),
               record(guide, 0, 'Family earthquake safety practice uses a supply kit.', page=2)]
    ranked = rank_local_passages(question, records, {item['id']: 0.1 for item in records},
                                 [earthquake, rain, guide], 4, 0.55)
    assert [item['metadata']['source_id'] for item in ranked] == [earthquake.source_id]


def test_nonunique_combination_and_generic_plan_do_not_force_a_source():
    north = document('north-earthquake-plan', 'North Contingency Plan for Earthquake')
    south = document('south-earthquake-plan', 'South Contingency Plan for Earthquake')
    guide = document('family-guide', 'Family Earthquake Safety Guide')
    worksheet = document('provisional-worksheet', 'Provisional Barangay Worksheet', worksheet=True)
    sources = [north, south, guide, worksheet]
    for question in ('What is the purpose of the earthquake contingency plan?',
                     'What does the plan say about North Hill?',
                     'What is the purpose of the plan?'):
        hard, _, topic = source_query(question, sources)
        assert not hard
        assert 'plan' in topic


def test_source_words_separated_by_topic_content_are_not_combined():
    source = document('ridge-safety-plan', 'Ridge Earthquake Safety Plan')
    guide = document('ridge-safety-guide', 'Ridge Earthquake Safety Guide')
    other = document('meadow-plan', 'Meadow Practice Plan')
    hard, _, topic = source_query('According to a plan, which supplies help families after an earthquake?',
                                  [source, guide, other])
    assert not hard and 'earthquake' in topic and 'plan' in topic


def test_multi_source_comparison_retains_both_explicit_combinations():
    earthquake = document('ridge-earthquake-plan', 'Contingency Plan for Earthquake')
    rain = document('ridge-weather-plan', 'Contingency Plan for Hydrometeorological Hazards')
    guide = document('ridge-family-guide', 'Family Earthquake Safety Guide')
    hard, _, _ = source_query('Compare the earthquake contingency plan and the family earthquake guide.',
                              [earthquake, rain, guide])
    assert hard == {earthquake.source_id, guide.source_id}


def test_metadata_filename_and_lightweight_quote_specs_keep_the_source_contract():
    from types import SimpleNamespace

    earthquake = document('ridge-earthquake-plan', 'Contingency Plan for Earthquake').model_copy(
        update={'file': 'reference/cedar-response-manual.md'})
    rain = document('ridge-weather-plan', 'Contingency Plan for Hydrometeorological Hazards')
    guide = document('ridge-family-guide', 'Family Earthquake Safety Guide')
    hard, _, topic = source_query('According to cedar-response-manual.md, what is its purpose?',
                                  [earthquake, rain, guide])
    assert hard == {earthquake.source_id} and 'purpose' in topic
    lightweight = [SimpleNamespace(source_id=item.source_id, title=item.title,
                                    file=item.source_id, source_type=item.source_type)
                   for item in [earthquake, rain, guide]]
    hard, _, topic = source_query('What is the purpose of the earthquake contingency plan?', lightweight)
    assert hard == {earthquake.source_id} and topic == ['purpose']


def test_semantic_only_paraphrase_still_works_and_unrelated_question_abstains():
    source = document('household-handbook', 'Household Handbook')
    records = [record(source, 0, 'Secure tall furniture before shaking starts.', page=7),
               record(source, 1, 'Practice sorting pencils into colored trays.', page=8)]
    ranked = rank_local_passages('What precautions reduce injury?', records,
                                {'household-handbook:0': 0.10, 'household-handbook:1': 0.95}, [source], 4, 0.55)
    assert ranked[0]['metadata']['page'] == 7
    assert rank_local_passages('How do I calibrate a telescope?', records,
                               {item['id']: 0.98 for item in records}, [source], 4, 0.55) == []


def test_next_page_continuation_keeps_its_own_locator_and_replaces_weak_cover():
    source = document('meridian-plan', 'Meridian Plan')
    records = [record(source, 0, 'Meridian Plan', page=1),
               record(source, 1, 'The four operational areas begin with prevention and readiness.', page=12),
               record(source, 2, 'Response protects the practice team. Restoration rebuilds the exercise space.', page=13),
               record(source, 3, 'Operational areas are discussed in workshop notes.', page=18)]
    ranked = rank_local_passages('What are the four operational areas in the Meridian Plan?', records,
                                {'meridian-plan:0': 0.0, 'meridian-plan:1': 0.2}, [source], 3, 0.55)
    assert {item['metadata']['page'] for item in ranked} == {12, 13, 18}
    neighbor = next(item for item in ranked if item['metadata']['page'] == 13)
    assert neighbor['passage'].startswith('Response protects')


def test_named_worksheet_rows_win_over_nearest_wrong_row_and_shorter_place_name():
    source = document('fictional-worksheet', 'Fictional provisional worksheet', worksheet=True)
    records = [record(source, 0, 'Barangay: Hill. Flood: Low (supplied; unverified).', page=None, section='Barangays row 2 — Hill'),
               record(source, 1, 'Barangay: North Hill. Flood: High (supplied; unverified).', page=None, section='Barangays row 3 — North Hill'),
               record(source, 2, 'Barangay: Lake Garden. Flood: Needs validation.', page=None, section='Barangays row 4 — Lake Garden'),
               record(source, 3, 'Barangay: Prairie. Notes mention North Hill and Lake Garden.', page=None, section='Barangays row 5 — Prairie')]
    ranked = rank_local_passages('Compare North Hill and Lake Garden in the worksheet.', records,
                                {'fictional-worksheet:0': 0.0, 'fictional-worksheet:3': 0.01}, [source], 4, 0.55)
    assert {item['metadata']['section'] for item in ranked} == {'Barangays row 3 — North Hill', 'Barangays row 4 — Lake Garden'}
    assert all(item['metadata']['page'] == 0 for item in ranked)


def test_explicit_pdf_source_does_not_route_a_named_place_to_worksheet():
    source = document('ridge-response-plan', 'Ridge Response Plan')
    worksheet = document('fictional-worksheet', 'Fictional provisional worksheet', worksheet=True)
    records = [record(source, 0, 'North Hill is named in the historical practice roster.', page=11),
               record(worksheet, 0, 'Barangay: North Hill. Flood: High (supplied; unverified).', page=None, section='Barangays row 3 — North Hill')]
    ranked = rank_local_passages('What does the Ridge Response Plan say about North Hill?', records,
                                {item['id']: 0.1 for item in records}, [source, worksheet], 4, 0.55)
    assert len(ranked) == 1 and ranked[0]['metadata']['source_id'] == source.source_id


def test_broad_worksheet_list_is_not_answered_with_arbitrary_nearest_rows():
    source = document('fictional-worksheet', 'Fictional provisional worksheet', worksheet=True)
    records = [record(source, index, f'Barangay: Synthetic {index}. Flood: High (supplied; unverified).',
                      page=None, section=f'Barangays row {index + 2} — Synthetic {index}') for index in range(8)]
    assert rank_local_passages('Which barangays have High flood values in the worksheet?', records,
                               {item['id']: 0.1 for item in records}, [source], 4, 0.55) == []
