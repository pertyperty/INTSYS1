"""Synthetic structured-view checks; no real private source content is bundled."""

import json
from pathlib import Path

import openpyxl
import pytest

from sandig.rag_knowledge_views import LocalKnowledgeViews, MAPS
from sandig.rag_local import LocalRagError, LocalRagStore


HEADERS = [
    'Barangay', 'Physical-Environmental Vulnerability Hazard', 'Forest Fire Hazard',
    'Landslide Hazard', 'Sinkhole Hazard', 'Seismic Hazard', 'Documented flood exposure',
    'Fault proximity', 'Per-hazard status / confidence', 'Source / page locators',
    'Scope and validation notes',
]


def write_workbook(path, rows, *, header_row=1):
    # Disposable synthetic fixtures only; the helper itself never writes XLSX.
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = 'Barangays'
    for _ in range(header_row - 1):
        sheet.append(['Synthetic instructions'])
    sheet.append(HEADERS)
    for name, landslide in rows:
        sheet.append([
            name, 'Moderate (rough map estimate; low confidence; sample only)', 'Needs validation',
            landslide, 'Needs validation', 'Very High (rough map estimate; low confidence; sample only)',
            'Not listed; needs validation', 'Needs validation',
            'Landslide: Documented exposure; confidence Moderate for exposure presence; no whole-barangay rating\n'
            'Forest fire: Needs validation; confidence Unknown',
            'Landslide: Synthetic plan, Table 5 p22; category footnote p24',
            'Synthetic localized exposure, not a uniform barangay class. No property safety clearance.',
        ])
    workbook.save(path)
    workbook.close()


@pytest.fixture
def views(tmp_path):
    write_workbook(tmp_path / 'worksheet.xlsx', [
        ('Sample Ridge (SR)', 'Very High susceptibility exposure (localized; documented)'),
        ('Sample Vale', 'Low Risk (supplied; unverified)'),
        ('Sample Grove', 'Low to High (rough map estimate; low confidence; sample only)'),
        ('Sample Field', 'Needs validation'),
        ('Sample Heights', 'High (rough map estimate; low confidence; sample only)'),
        ('Sample Flats', 'Low (rough map estimate; low confidence; sample only)'),
        ('Sample Meadow', 'Low confidence; High risk'),
        ('Sample Plain', 'Moderate & High Risk (supplied; unverified)'),
    ])
    manifest = {'schema_version': 1, 'documents': [{
        'source_id': 'barangay-worksheet', 'file': 'worksheet.xlsx', 'sheet_name': 'Barangays',
        'title': 'Synthetic worksheet', 'publisher': 'Test fixture', 'version': 'v1',
        'historical': True, 'confidential': True, 'source_type': 'worksheet',
        'verification_status': 'unverified', 'description': 'Synthetic provisional planning worksheet.',
    }]}
    path = tmp_path / 'manifest.json'
    path.write_text(json.dumps(manifest))
    maps = tmp_path / 'maps'
    maps.mkdir()
    for record in MAPS.values():
        # Asset resolution only checks an allowlisted file; no image decoding is
        # needed in these tests, and no real uploaded image is copied into tests.
        (maps / record['file']).write_bytes(b'SYNTHETIC_IMAGE_FIXTURE')
    return LocalKnowledgeViews(LocalRagStore(path, tmp_path / 'index'))


def test_profile_preserves_real_row_qualifiers_unknowns_and_one_shared_citation(views):
    result = views.query('What are the risks in Sample Ridge?')
    assert len(result['worksheet_results']) == 5
    assert len(result['citations']) == 1
    assert {item['citation'] for item in result['worksheet_results']} == {1}
    assert {item['row'] for item in result['worksheet_results']} == {2}
    landslide = next(item for item in result['worksheet_results'] if item['hazard'] == 'Landslide Hazard')
    assert landslide['value'] == 'Very High susceptibility exposure (localized; documented)'
    assert 'no whole-barangay rating' in landslide['note']
    assert landslide['note'].startswith('Classroom worksheet.')
    assert 'Supplied ratings and rough map samples need validation' in landslide['note']
    assert 'p22' in landslide['note'] and 'p24' in landslide['note']
    assert any(item['value'] == 'Needs validation' for item in result['worksheet_results'])
    citation = result['citations'][0]
    assert citation['section'] == 'Barangays row 2 — Sample Ridge (SR)'
    assert citation['page'] is None and citation['source_type'] == 'worksheet'
    assert citation['verification_status'] == 'unverified'
    assert citation['historical'] and citation['confidential']
    assert 'Landslide Hazard: ' + landslide['value'] in citation['passage']
    assert result['model'] is None and not result['web_search_used']


def test_low_class_filter_includes_ranges_and_excludes_confidence_and_unknown_cells(views):
    result = views.query('Show all low risk barangays in Baguio for landslide')
    assert [item['barangay'] for item in result['worksheet_results']] == ['Sample Vale', 'Sample Flats', 'Sample Grove']
    assert [item['citation'] for item in result['worksheet_results']] == [1, 2, 3]
    assert [item['section'] for item in result['citations']] == [
        'Barangays row 3 — Sample Vale', 'Barangays row 7 — Sample Flats', 'Barangays row 4 — Sample Grove',
    ]
    assert '3 of 8' in result['answer']
    assert 'Provisional' in result['answer'] and 'Mixed ranges including Low' in result['answer']
    assert 'unverified' not in result['answer']
    assert result['worksheet_results'][0]['value'] == 'Low Risk (supplied; unverified)'


def test_high_and_very_high_include_ranges_and_remain_distinct(views):
    result = views.query('List all high landslide risk barangays')
    assert [item['barangay'] for item in result['worksheet_results']] == ['Sample Heights', 'Sample Grove', 'Sample Plain']
    very_high = views.query('Which barangays have very high landslide risk?')
    assert [item['barangay'] for item in very_high['worksheet_results']] == ['Sample Ridge (SR)']
    assert 'localized; documented' in very_high['worksheet_results'][0]['value']


@pytest.mark.parametrize('question', [
    'List low confidence landslide entries',
    'List barangays that are not low risk for landslides',
    'List barangays above moderate landslide risk',
    'List all low landslide risk places within 100 meters of my house',
    'What are the four thematic areas of the disaster plan?',
    'What is the purpose of the earthquake contingency plan?',
])
def test_unsupported_semantics_continue_to_regular_rag(views, question):
    assert views.query(question) is None


@pytest.mark.parametrize('question', [
    'According to the earthquake contingency plan, what landslide risks are documented for Sample Ridge?',
    'What does the plan say about landslide risks in Sample Ridge?',
    'What hazards in Sample Ridge are described in the PDF?',
    'What does the source document say about risks in Sample Ridge?',
    'Compare the worksheet and contingency plan for Sample Ridge landslide risk.',
    'CP EQ landslide information for Sample Ridge',
])
def test_explicit_document_request_never_becomes_a_named_worksheet_profile(views, question):
    # Documentary questions must not even depend on the worksheet being readable.
    (views.store.manifest_path.parent / 'worksheet.xlsx').write_bytes(b'INVALID_XLSX')
    assert views.query(question) is None


def test_manifest_source_acronym_preserves_document_intent(views):
    manifest = json.loads(views.store.manifest_path.read_text())
    manifest['documents'].append({'source_id': 'synthetic-urm-plan', 'file': 'urban.md',
                                  'title': 'Urban Risk Management Plan', 'publisher': 'Test fixture', 'version': 'v1'})
    views.store.manifest_path.write_text(json.dumps(manifest))
    assert views.query('What does URM record about Sample Ridge hazards?') is None


def test_explicit_map_request_can_show_an_image_without_substituting_worksheet_data(views):
    result = views.query('Open the landslide map in the plan for Sample Ridge.')
    assert [item['id'] for item in result['maps']] == ['landslide']
    assert not result['worksheet_results']


def test_query_reads_edited_workbook_without_index_or_stale_json(views):
    assert views.query('List low landslide risk barangays')['worksheet_results']
    write_workbook(views.store.manifest_path.parent / 'worksheet.xlsx', [('New Synthetic Place', 'Moderate')], header_row=3)
    result = views.query('List low landslide risk barangays')
    assert not result['worksheet_results']
    assert '0 of 1' in result['answer'] and 'does not establish' in result['answer']
    profile = views.query('Landslide risk in New Synthetic Place')
    assert profile['worksheet_results'][0]['row'] == 4
    assert profile['worksheet_results'][0]['value'] == 'Moderate'
    assert not views.store.index_dir.exists()


def test_all_129_matches_are_returned_with_stable_citation_indices(views):
    rows = [(f'Synthetic Barangay {index:03}', 'Low Risk (supplied; unverified)') for index in range(129)]
    write_workbook(views.store.manifest_path.parent / 'worksheet.xlsx', rows)
    result = views.query('All low risk Baguio for landslide')
    assert len(result['worksheet_results']) == len(result['citations']) == 129
    assert [item['citation'] for item in result['worksheet_results']] == list(range(1, 130))
    assert result['worksheet_results'][-1]['row'] == 130
    assert result['citations'][-1]['section'] == 'Barangays row 130 — Synthetic Barangay 128'
    assert '129 of 129' in result['answer']


def test_workbook_over_limit_is_rejected_without_a_partial_list(views):
    write_workbook(views.store.manifest_path.parent / 'worksheet.xlsx', [(f'Place {i}', 'Low') for i in range(130)])
    with pytest.raises(LocalRagError, match='no partial list') as error:
        views.query('List low landslide risk barangays')
    assert error.value.code == 'manifest_invalid'


def test_overlong_value_is_not_silently_stripped_of_qualifiers(views):
    write_workbook(views.store.manifest_path.parent / 'worksheet.xlsx', [('Example', 'Low (' + 'x' * 1000 + ')')])
    with pytest.raises(LocalRagError, match='without removing its qualifications'):
        views.query('What are the risks in Example?')


def test_named_hazard_lookup_does_not_claim_it_matches_requested_low_class(views):
    result = views.query('Is Sample Ridge low risk for landslide?')
    assert len(result['worksheet_results']) == 1
    assert result['worksheet_results'][0]['value'].startswith('Very High')
    assert 'Sample Ridge (SR) — Hazard Profile' in result['answer']
    assert 'Very High' in result['answer']


def test_flood_image_is_labeled_vulnerability_and_forest_blank_is_unknown(views):
    result = views.query('Show me the flood hazard map')
    assert [item['id'] for item in result['maps']] == ['physical-environmental']
    assert 'vulnerability' in result['maps'][0]['title']
    assert 'not direct flood susceptibility' in result['answer']
    assert set(result['maps'][0]) == {'id', 'title', 'alt', 'note'}
    all_maps = views.query('Show all Baguio hazard maps')
    assert len(all_maps['maps']) == 6
    fire = next(item for item in all_maps['maps'] if item['id'] == 'forest-fire')
    assert 'Uncolored' in fire['note'] and 'zero' in fire['note']
    assert 'maps/' not in json.dumps(all_maps)
    assert 'worksheet.xlsx' not in json.dumps(all_maps)


def test_map_only_request_does_not_need_a_readable_workbook(views):
    (views.store.manifest_path.parent / 'worksheet.xlsx').write_bytes(b'INVALID_XLSX')
    result = views.query('Show the landslide hazard map')
    assert [item['id'] for item in result['maps']] == ['landslide']


def test_map_and_filter_can_return_both_structured_views(views):
    result = views.query('Show the landslide map and list all low risk barangays')
    assert len(result['maps']) == 1
    assert len(result['worksheet_results']) == 3


def test_missing_map_does_not_claim_an_image_was_shown_or_hide_worksheet(views):
    (views.store.manifest_path.parent / 'maps' / 'landslide map.webp').unlink()
    result = views.query('Show the landslide map and list all low risk barangays')
    assert not result['maps'] and len(result['worksheet_results']) == 3
    assert 'map image is unavailable' in result['answer']
    assert 'map is shown' not in result['answer']


def test_assets_resolve_only_fixed_maps_or_manifest_pdf_xlsx(views):
    path, mime, filename = views.map_asset('landslide')
    assert path.name == filename == 'landslide map.webp' and mime == 'image/webp'
    path, mime, filename = views.document_asset('barangay-worksheet')
    assert path.name == filename == 'worksheet.xlsx' and 'spreadsheetml' in mime
    for method, identifier in [(views.map_asset, '../manifest.json'), (views.map_asset, 'other'),
                               (views.document_asset, '../manifest.json'), (views.document_asset, 'unknown')]:
        with pytest.raises(LocalRagError) as error:
            method(identifier)
        assert error.value.code == 'not_found'


def test_asset_resolution_rejects_symlink_escape(views, tmp_path):
    outside = tmp_path.parent / (tmp_path.name + '-outside.pdf')
    outside.write_bytes(b'OUTSIDE_SECRET')
    target = views.store.manifest_path.parent / 'maps' / 'landslide map.webp'
    target.unlink()
    target.symlink_to(outside)
    with pytest.raises(LocalRagError) as error:
        views.map_asset('landslide')
    assert error.value.code == 'not_found'
    assert str(outside) not in str(error.value)
    manifest = json.loads(views.store.manifest_path.read_text())
    manifest['documents'][0]['file'] = 'escape.pdf'
    (views.store.manifest_path.parent / 'escape.pdf').symlink_to(outside)
    views.store.manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(LocalRagError) as error:
        views.document_asset('barangay-worksheet')
    assert error.value.code == 'not_found'


def test_manifest_text_source_is_not_a_downloadable_document(views):
    manifest = json.loads(views.store.manifest_path.read_text())
    manifest['documents'][0]['file'] = 'internal.txt'
    (views.store.manifest_path.parent / 'internal.txt').write_text('SYNTHETIC_INTERNAL_FILE')
    views.store.manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(LocalRagError) as error:
        views.document_asset('barangay-worksheet')
    assert error.value.code == 'not_found'


def test_singular_barangay_filter_range_filter_and_info_profile(views):
    singular = views.query('Show all barangay thats low risk in landslide')
    assert [item['barangay'] for item in singular['worksheet_results']] == ['Sample Vale', 'Sample Flats', 'Sample Grove']

    mixed = views.query('Show all barangays with moderate to high risk in landslide')
    assert [item['barangay'] for item in mixed['worksheet_results']] == ['Sample Plain']

    info = views.query('Tell me about Sample Ridge')
    assert info is not None
    assert len(info['worksheet_results']) == 5
    assert 'Sample Ridge (SR)' in info['answer']


def test_real_enriched_barangay_workbook_has_all_129_processed_profiles():
    manifest_path = Path(__file__).resolve().parents[1] / 'data' / 'source-downloads' / 'manifest.json'
    real_views = LocalKnowledgeViews(LocalRagStore(manifest_path=manifest_path))
    low_landslide = real_views.query('Show all barangay thats low risk in landslide')
    assert low_landslide is not None
    assert len(low_landslide['worksheet_results']) == 81
    assert 'of 129** recorded barangays' in low_landslide['answer']
    assert 'Exact Low (28)' in low_landslide['answer']
    assert 'Ambiong' in low_landslide['answer']

    high_landslide = real_views.query('Show all barangays with High risk in landslide')
    assert high_landslide is not None
    assert len(high_landslide['worksheet_results']) == 23
    assert 'Bayan Park East' in high_landslide['answer']
    # Continuous ranges like "Moderate to Very High Risk" and "Very Low to Very High Risk" span High!
    assert 'Asin Road (Moderate to Very High Risk)' in high_landslide['answer']
    assert 'Irisan (Very Low to Very High Risk)' in high_landslide['answer']

    low_all = real_views.query('what are the low risk hazard areas in baguio?')
    assert low_all is not None
    assert low_all['evidence_status'] == 'partially_supported'
    assert len(low_all['worksheet_results']) == 117
    assert '| Landslide | **28** | 53 | **81** |' in low_all['answer']
    assert '| Sinkhole | **56** | 10 | **66** |' in low_all['answer']
    assert 'Barangays with Low / Very Low in Both Landslide & Sinkhole (33)' in low_all['answer']
    assert 'Ambiong' in low_all['answer']

    high_all = real_views.query('what are the high risk areas in baguio?')
    assert high_all is not None
    assert len(high_all['worksheet_results']) == 90
    assert '| Landslide | **1** | 22 | **23** |' in high_all['answer']
    assert 'Asin Road' in high_all['answer']
    assert 'Atok Trail' in high_all['answer']

    irisan = real_views.query('Information about Barangay Irisan')
    assert irisan is not None
    assert len(irisan['worksheet_results']) == 5
    assert '1430300050' in irisan['answer']
    assert '36,562' in irisan['answer']
    assert 'Irisan Health Center' in irisan['answer']


def test_location_aware_rag_resolves_baguio_polygons_and_handles_outside_or_missing():
    from types import SimpleNamespace
    from sandig.llm_rag_chat import _is_markdown_table, quote_search_phrase, source_spans

    manifest_path = Path(__file__).resolve().parents[1] / 'data' / 'source-downloads' / 'manifest.json'
    real_views = LocalKnowledgeViews(LocalRagStore(manifest_path=manifest_path))

    here_irisan = real_views.query(
        'what is the risk category here',
        location=SimpleNamespace(latitude=16.4190, longitude=120.5560, accuracy=35.0),
    )
    assert here_irisan is not None
    assert here_irisan['evidence_status'] == 'partially_supported'
    assert 'Current Location Hazard Profile: **Irisan**' in here_irisan['answer']
    assert len(here_irisan['worksheet_results']) == 5

    here_burnham = real_views.query(
        'what is the risk at my current location?',
        location=SimpleNamespace(latitude=16.4120, longitude=120.5930, accuracy=40.0),
    )
    assert here_burnham is not None
    assert 'Legarda-Burnham-Kisad' in here_burnham['answer']

    here_camp7_landslide = real_views.query(
        'what is the landslide risk here?',
        location=SimpleNamespace(latitude=16.3820, longitude=120.6010, accuracy=25.0),
    )
    assert here_camp7_landslide is not None
    assert 'Camp 7' in here_camp7_landslide['answer']
    assert len(here_camp7_landslide['worksheet_results']) == 1

    outside = real_views.query(
        'what is the risk category here',
        location=SimpleNamespace(latitude=14.5995, longitude=120.9842, accuracy=50.0),
    )
    assert outside is not None
    assert outside['evidence_status'] == 'insufficient_evidence'
    assert 'outside Baguio City' in outside['answer']

    no_loc = real_views.query('what is the risk category here', location=None)
    assert no_loc is not None
    assert no_loc['evidence_status'] == 'insufficient_evidence'
    assert 'Location** toggle' in no_loc['answer']

    or_filter = real_views.query('which barangays have high or very high landslide risk?')
    assert or_filter is not None
    assert 'Atok Trail' in or_filter['answer']
    assert 'Bayan Park East' in or_filter['answer']

    # Markdown pipe tables in PDF passages must stay intact as multi-line tables, not flattened pipes
    md_passage = (
        'Directory of stations.\n\n'
        '| Station | Hotline | Mobile |\n'
        '| --- | --- | --- |\n'
        '| Baguio City Fire Station | 160 | 0909-255-4801 |\n'
        '| Aurora Hill Sub-Station | 661-7169 | — |'
    )
    spans = source_spans(md_passage)
    table_spans = [s for s in spans if _is_markdown_table(s)]
    assert len(table_spans) == 1
    assert '| --- | --- | --- |' in table_spans[0]
    assert '\n| Baguio City Fire Station | 160 | 0909-255-4801 |' in table_spans[0]
    phrase = quote_search_phrase(table_spans[0])
    assert phrase and '|' not in phrase and '---' not in phrase


def test_evacuation_areas_nearest_by_location_by_barangay_and_citywide():
    from types import SimpleNamespace

    manifest_path = Path(__file__).resolve().parents[1] / 'data' / 'source-downloads' / 'manifest.json'
    real_views = LocalKnowledgeViews(LocalRagStore(manifest_path=manifest_path))

    # 1. Nearest evacuation area with Location ON (Burnham Park -> Legarda-Burnham-Kisad)
    near_burnham = real_views.query(
        'where is the nearest evacuation area?',
        location=SimpleNamespace(latitude=16.4120, longitude=120.5930, accuracy=30.0),
    )
    assert near_burnham is not None
    assert near_burnham['evidence_status'] == 'partially_supported'
    assert 'Legarda-Burnham-Kisad' in near_burnham['answer']
    assert 'Athletic Bowl' in near_burnham['answer']
    assert 'Lower Rock Quarry Evacuation Center' in near_burnham['answer']
    assert near_burnham['citations'][0]['source_id'] == 'baguio-ldrrm-plan'
    assert near_burnham['citations'][0]['page'] == 31

    # 2. Nearest evacuation area with Location OFF
    near_off = real_views.query('where is the nearest evacuation area?', location=None)
    assert near_off is not None
    assert 'Location sharing is currently off' in near_off['answer']
    assert 'Lower Rock Quarry Evacuation Center' in near_off['answer']

    # 3. Nearest evacuation area in a named Baguio barangay
    in_camp7 = real_views.query('where is the nearest evacuation area in Camp 7?')
    assert in_camp7 is not None
    assert 'Camp 7 Elementary School' in in_camp7['answer']
    assert 'In barangay' in in_camp7['answer']

    in_ambiong = real_views.query('where is the nearest evacuation area in Ambiong?')
    assert in_ambiong is not None
    assert 'Brookspoint Primary School' in in_ambiong['answer']
    assert 'Aurora Hill Evacuation Center' in in_ambiong['answer']

    # 4. Citywide evacuation areas directory ("Can you provide evacuation areas?")
    directory = real_views.query('Can you provide evacuation areas?')
    assert directory is not None
    assert 'Lower Rock Quarry Evacuation Center' in directory['answer']
    assert 'Aurora Hill Evacuation Center' in directory['answer']
    assert '65 CSWDO Temporary Evacuation Centers' in directory['answer']
    assert 'Adiwang Elementary School' in directory['answer']
    assert 'University of the Cordilleras High School' in directory['answer']

    # 5. Outside Baguio City coordinates
    outside = real_views.query(
        'where is the nearest evacuation area?',
        location=SimpleNamespace(latitude=14.5995, longitude=120.9842, accuracy=50.0),
    )
    assert outside is not None
    assert outside['evidence_status'] == 'insufficient_evidence'
    assert 'outside Baguio City' in outside['answer']

    # 6. Explicit self-location statements ("I am located in ___") when location is OFF or even with different GPS
    loc_irisan = real_views.query('I am located in Irisan', location=None)
    assert loc_irisan is not None
    assert loc_irisan['evidence_status'] == 'partially_supported'
    assert 'Irisan — Hazard Profile & Nearest Evacuation Areas' in loc_irisan['answer']
    assert 'Irisan National High School' in loc_irisan['answer']
    assert len(loc_irisan['worksheet_results']) == 5
    assert len(loc_irisan['citations']) == 2

    # Explicitly named barangay overrides any different GPS coordinates
    loc_override = real_views.query(
        'I am located in Camp 7',
        location=SimpleNamespace(latitude=16.4120, longitude=120.5930, accuracy=25.0),
    )
    assert loc_override is not None
    assert 'Camp 7 — Hazard Profile & Nearest Evacuation Areas' in loc_override['answer']
    assert 'Camp 7 Elementary School' in loc_override['answer']

    # Reversed directional alias ("Lower Rock Quarry" -> "Rock Quarry Lower") and landmark ("Session Road")
    loc_rq = real_views.query('I am located in Lower Rock Quarry', location=None)
    assert loc_rq is not None
    assert 'Rock Quarry Lower' in loc_rq['answer']
    assert 'Lower Rock Quarry Evacuation Center' in loc_rq['answer']

    loc_session = real_views.query('I am located in Session Road', location=None)
    assert loc_session is not None
    assert 'Session Road Area' in loc_session['answer']

    # Non-Baguio self-location statement returns clean Baguio-only notice instead of stale quotes
    loc_manila = real_views.query('I am located in Manila', location=None)
    assert loc_manila is not None
    assert loc_manila['evidence_status'] == 'insufficient_evidence'
    assert 'Baguio City' in loc_manila['answer']
