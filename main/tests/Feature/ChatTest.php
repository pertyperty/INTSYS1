<?php

use App\Services\ConversationStore;
use Illuminate\Http\Client\Request;
use Illuminate\Support\Facades\Http;
use Illuminate\Testing\TestResponse;

function chatReply(array $overrides = []): array
{
    return array_replace([
        'answer' => 'General preparedness guidance.',
        'response_type' => 'preparedness',
        'evidence_status' => 'insufficient_evidence',
        'citations' => [],
        'web_search_used' => false,
        'checked_at' => null,
        'model' => 'llama3.1:8b',
    ], $overrides);
}

function modelsReply(array $overrides = []): array
{
    return array_replace([
        'default_model' => 'llama3.1:8b',
        'models' => [
            ['name' => 'llama3.1:8b', 'size' => 4920753328],
            ['name' => 'gemma3:4b', 'size' => 3338801804],
        ],
    ], $overrides);
}

function knowledgeReply(array $overrides = []): array
{
    return array_replace([
        'status' => 'ready', 'ready' => true, 'message' => 'Local documents and models are ready.',
        'document_count' => 3, 'indexed_documents' => 3, 'chunk_count' => 24,
        'embedding_model' => 'qwen3-embedding:0.6b', 'chat_model' => 'qwen2.5:3b',
        'historical' => true, 'confidential' => true,
    ], $overrides);
}

function fakeChat(array $reply = [], array $extraFakes = []): void
{
    Http::fake([
        '127.0.0.1:8001/api/v1/knowledge/status' => Http::response(knowledgeReply()),
        '127.0.0.1:8001/api/v1/models' => Http::response(modelsReply()),
        '127.0.0.1:8001/api/v1/chat' => Http::response(chatReply($reply)),
        ...$extraFakes,
    ]);
}

function richEvidenceReply(): array
{
    return chatReply([
        'answer' => 'The planning reference states: “Keep a prepared household kit.” [1]',
        'evidence_status' => 'partially_supported',
        'citations' => [
            ['kind' => 'indexed_document', 'source_id' => 'sample-plan', 'title' => 'Synthetic planning reference',
                'publisher' => 'Sample office', 'page' => 12, 'passage' => 'Keep a prepared household kit.',
                'source_type' => 'document', 'historical' => true, 'confidential' => true, 'verification_status' => 'local'],
            ['kind' => 'indexed_document', 'source_id' => 'sample-workbook', 'title' => 'Synthetic worksheet',
                'publisher' => 'Sample team', 'page' => null, 'section' => 'Barangays row 7 — Sample Barangay',
                'passage' => 'Sample Barangay. Low (provisional). Needs validation.', 'source_type' => 'worksheet',
                'historical' => true, 'confidential' => true, 'verification_status' => 'unverified'],
        ],
        'source_quotes' => [['citation' => 1, 'text' => 'Keep a prepared household kit.', 'search_text' => 'prepared household kit']],
        'maps' => [['id' => 'landslide', 'title' => 'Sample landslide reference map', 'alt' => 'Supplied reference map with a legend.', 'note' => 'Reference only; no current warning is inferred.']],
        'worksheet_results' => [['barangay' => 'Sample Barangay', 'row' => 7, 'hazard' => 'Landslide Hazard',
            'value' => 'Low (provisional)', 'note' => 'Needs validation. Exact qualifier retained.', 'source_id' => 'sample-workbook', 'citation' => 2]],
    ]);
}

function richEvidenceStream(array $reply): string
{
    return implode("\n", array_map(fn (array $event): string => json_encode($event), [
        ['type' => 'meta', ...$reply], ['type' => 'token', 'text' => $reply['answer']], ['type' => 'done', 'answer' => $reply['answer']],
    ]))."\n";
}

function worksheetReply(int $count = 129, bool $largeNotes = false): array
{
    $citations = [];
    $rows = [];
    for ($number = 1; $number <= $count; $number++) {
        $citations[] = ['kind' => 'indexed_document', 'source_id' => 'sample-workbook', 'title' => 'Synthetic worksheet',
            'publisher' => 'Sample team', 'page' => null, 'section' => 'Barangays row '.($number + 1).' — Sample '.$number,
            'passage' => str_repeat('Synthetic recorded context. ', 80).'Keep the complete final qualification.',
            'source_type' => 'worksheet', 'confidential' => true, 'verification_status' => 'unverified'];
        $rows[] = ['barangay' => 'Sample '.$number, 'row' => $number + 1, 'hazard' => 'Landslide Hazard',
            'value' => 'Low (provisional; needs validation)',
            'note' => $largeNotes ? str_repeat('Qualification retained. ', 60) : 'Needs validation; not a current safety clearance.',
            'source_id' => 'sample-workbook', 'citation' => $number];
    }

    return chatReply(['answer' => 'Recorded worksheet results are shown below.', 'evidence_status' => 'partially_supported',
        'citations' => $citations, 'worksheet_results' => $rows]);
}

function lastChatPayload(): array
{
    $recorded = Http::recorded(fn (Request $request): bool => $request->url() === 'http://127.0.0.1:8001/api/v1/chat');

    return $recorded->last()[0]->data();
}

function assertComposerChoices(TestResponse $response, string $mode, bool $webOff): void
{
    $document = new DOMDocument;
    $document->loadHTML($response->getContent(), LIBXML_NOERROR | LIBXML_NOWARNING);
    $xpath = new DOMXPath($document);
    $form = '//form[@id="chat-form"]';

    expect($xpath->query($form.'//input[@name="answer_mode"]'))->toHaveCount(2);
    foreach (['rag', 'llm'] as $value) {
        $radio = $xpath->query($form.'//input[@type="radio" and @name="answer_mode" and @value="'.$value.'"]')->item(0);
        expect($radio)->toBeInstanceOf(DOMElement::class);
        expect($radio->hasAttribute('checked'))->toBe($mode === $value);
        expect(trim($radio->parentNode->textContent))->toBe(strtoupper($value));
    }

    $webSwitch = $xpath->query($form.'//input[@type="checkbox" and @name="web_off" and @value="0" and @role="switch"]')->item(0);
    expect($webSwitch)->toBeInstanceOf(DOMElement::class);
    expect($webSwitch->hasAttribute('checked'))->toBe(! $webOff);
    expect($webSwitch->parentNode->textContent)->toContain('Web search');
    expect($xpath->query($form.'//input[@type="hidden" and @name="web_off" and @value="1"]'))->toHaveCount(1);
}

beforeEach(function () {
    config(['services.sandig.token' => 'server-test-token']);
    Http::preventStrayRequests();
    $this->chatInput = ['message' => 'How do I prepare?'];
});

test('document RAG is the default while LLM and web search remain independent choices', function () {
    fakeChat();

    $response = $this->get('/')->assertOk()
        ->assertSee('data-answer-mode="rag"', false)
        ->assertSee('Document RAG')
        ->assertSee('Local knowledge ready')
        ->assertSee('3 / 3 documents indexed');
    assertComposerChoices($response, 'rag', true);

    $this->post('/chat', $this->chatInput + ['latitude' => 16.4, 'longitude' => 120.6])->assertStatus(303);
    expect(lastChatPayload())->toMatchArray([
        'answer_mode' => 'rag',
        'allow_web_search' => false,
        'auto_web_search' => false,
        'location' => ['latitude' => 16.4, 'longitude' => 120.6, 'accuracy' => null],
    ])->toHaveKeys(['temperature', 'max_tokens', 'num_ctx'])->not->toHaveKey('history');

    $this->post('/chat', $this->chatInput + ['web_off' => '0'])->assertStatus(303);
    expect(lastChatPayload())->toMatchArray(['answer_mode' => 'rag', 'allow_web_search' => true, 'auto_web_search' => true]);

    $this->post(route('chat.settings'), ['response_detail' => 'standard', 'answer_mode' => 'llm'])->assertStatus(303);
    $this->post('/chat', $this->chatInput)->assertStatus(303);
    expect(lastChatPayload())->toHaveKey('answer_mode', 'llm')->toHaveKey('allow_web_search', true)->toHaveKey('history');

    $this->post('/chat', $this->chatInput + ['web_off' => '1'])->assertStatus(303);
    expect(lastChatPayload())->toMatchArray(['answer_mode' => 'llm', 'allow_web_search' => false]);

    $this->post(route('chat.settings'), ['response_detail' => 'standard', 'answer_mode' => 'rag'])->assertStatus(303);
    $this->post('/chat', $this->chatInput)->assertStatus(303);
    expect(lastChatPayload())->toMatchArray(['answer_mode' => 'rag', 'allow_web_search' => false]);
});

test('composer mode and web choices apply immediately and persist on reload', function (bool $streaming, string $mode, bool $webOff) {
    $this->withSession(['sandig.settings' => ['answer_mode' => $mode === 'rag' ? 'llm' : 'rag', 'web_off' => ! $webOff]]);
    fakeChat([], ['127.0.0.1:8001/api/v1/chat/stream' => Http::response(richEvidenceStream(chatReply()))]);
    $conversationId = '11111111-1111-4111-8111-111111111111';
    (new ConversationStore(session()->driver()))->recordExchange(
        $conversationId,
        'First question?',
        chatReply(['answer' => 'First answer.']),
    );
    $endpoint = $streaming ? '/chat/stream' : '/chat';

    $response = $this->post($endpoint, [
        'message' => 'Follow-up question?',
        'conversation_id' => $conversationId,
        'answer_mode' => $mode,
        'web_off' => $webOff ? '1' : '0',
        'latitude' => 16.4023,
        'longitude' => 120.596,
        'accuracy' => 15,
    ]);

    if ($streaming) {
        $response->assertOk();
        expect($response->streamedContent())->toContain('"type":"done"')->not->toContain('"type":"error"');
    } else {
        $response->assertStatus(303)->assertRedirect(route('chat.show', ['conversation' => $conversationId]));
    }
    $response->assertSessionHas('sandig.settings.answer_mode', $mode)
        ->assertSessionHas('sandig.settings.web_off', $webOff);
    $requests = Http::recorded(fn (Request $request): bool => $request->url() === 'http://127.0.0.1:8001/api/v1'.$endpoint);
    expect($requests)->toHaveCount(1);
    $payload = $requests->first()[0]->data();
    expect($payload)->toMatchArray([
        'answer_mode' => $mode,
        'allow_web_search' => ! $webOff,
        'auto_web_search' => ! $webOff,
    ]);
    expect($payload['location'])->toBe(['latitude' => 16.4023, 'longitude' => 120.596, 'accuracy' => 15.0]);
    if ($mode === 'llm') {
        expect($payload['history'])->toBe([
            ['role' => 'user', 'content' => 'First question?'],
            ['role' => 'assistant', 'content' => 'First answer.'],
        ]);
    } else {
        expect($payload)->not->toHaveKey('history');
    }

    $reloaded = $this->get(route('chat.show', ['conversation' => $conversationId]))->assertOk()
        ->assertSee('Follow-up question?')
        ->assertSee('General preparedness guidance.')
        ->assertSee('data-answer-mode="'.$mode.'"', false)
        ->assertViewHas('settings', fn (array $settings): bool => $settings['answer_mode'] === $mode && $settings['web_off'] === $webOff);
    assertComposerChoices($reloaded, $mode, $webOff);
})->with(['normal form' => false, 'stream' => true])->with([
    'RAG with web off' => ['rag', true],
    'RAG with web on' => ['rag', false],
    'LLM with web off' => ['llm', true],
    'LLM with web on' => ['llm', false],
]);

test('changing composer mode without a web field preserves the chosen web state', function (bool $streaming, bool $webOff) {
    $this->withSession(['sandig.settings' => ['answer_mode' => 'rag', 'web_off' => $webOff]]);
    fakeChat([], ['127.0.0.1:8001/api/v1/chat/stream' => Http::response(richEvidenceStream(chatReply()))]);
    $endpoint = $streaming ? '/chat/stream' : '/chat';

    $response = $this->post($endpoint, ['message' => 'How do I prepare?', 'answer_mode' => 'llm']);

    if ($streaming) {
        $response->assertOk();
        expect($response->streamedContent())->toContain('"type":"done"');
    } else {
        $response->assertStatus(303);
    }
    $response->assertSessionHas('sandig.settings.answer_mode', 'llm')
        ->assertSessionHas('sandig.settings.web_off', $webOff);
    Http::assertSent(fn (Request $request): bool => $request->url() === 'http://127.0.0.1:8001/api/v1'.$endpoint
        && $request['answer_mode'] === 'llm'
        && $request['allow_web_search'] === ! $webOff
        && $request['auto_web_search'] === ! $webOff);
})->with(['normal form' => false, 'stream' => true])->with(['web off' => true, 'web on' => false]);

test('invalid composer modes return 422 without changing preferences or sending a chat request', function (bool $streaming, mixed $mode) {
    $settings = ['answer_mode' => 'rag', 'web_off' => true, 'detail' => 'brief'];
    $this->withSession(['sandig.settings' => $settings]);
    fakeChat();

    $response = $this->post($streaming ? '/chat/stream' : '/chat', [
        'message' => 'How do I prepare?',
        'answer_mode' => $mode,
        'web_off' => '0',
        'response_detail' => 'detailed',
    ]);

    $response->assertUnprocessable()->assertSessionHas('sandig.settings', $settings);
    if ($streaming) {
        $response->assertJsonPath('detail', 'Choose RAG or LLM, then try again.');
    } else {
        $response->assertSee('Choose RAG or LLM, then try again.');
    }
    Http::assertNotSent(fn (Request $request): bool => str_contains($request->url(), '/api/v1/chat'));
    expect(session('sandig.conversations', []))->toBe([]);
})->with(['normal form' => false, 'stream' => true])->with([
    'unknown mode' => ['retrieval'],
    'empty mode' => [''],
    'array mode' => [['llm']],
]);

test('invalid questions do not save otherwise valid composer choices', function (bool $streaming) {
    $settings = ['answer_mode' => 'rag', 'web_off' => true, 'detail' => 'brief'];
    $this->withSession(['sandig.settings' => $settings]);
    fakeChat();

    $response = $this->post($streaming ? '/chat/stream' : '/chat', [
        'message' => '',
        'answer_mode' => 'llm',
        'web_off' => '0',
        'response_detail' => 'detailed',
    ]);

    $response->assertUnprocessable()->assertSessionHas('sandig.settings', $settings);
    Http::assertNotSent(fn (Request $request): bool => str_contains($request->url(), '/api/v1/chat'));
})->with(['normal form' => false, 'stream' => true]);

test('chat shell renders model settings, streaming form and web search off by default', function () {
    $this->withSession(['sandig.settings' => ['answer_mode' => 'llm']]);
    Http::fake(['127.0.0.1:8001/api/v1/models' => Http::response(modelsReply())]);

    $response = $this->get('/')
        ->assertOk()
        ->assertHeader('Cache-Control', 'no-store, private')
        ->assertSee('name="_token"', false)
        ->assertSee('href="tel:911"', false)
        ->assertSee('id="chat-drawer"', false)
        ->assertSee('New chat')
        ->assertSee('Recent chats')
        ->assertSee('id="web-search-switch"', false)
        ->assertDontSee('Send with web search (this request only)')
        ->assertSee('id="privacy-disclosure"', false)
        ->assertSee('Privacy &amp; external services', false)
        ->assertSee('up to 200 characters of your trimmed question text')
        ->assertSee('Open-Meteo')
        ->assertSee('GPS fields are not sent to Brave/Wikipedia or stored in chat history')
        ->assertSee('data-stream-url="'.route('chat.stream').'"', false)
        ->assertSee('id="setting-model"', false)
        ->assertSee('llama3.1:8b')
        ->assertSee('gemma3:4b')
        ->assertSee('id="setting-temperature"', false)
        ->assertSee('id="setting-top-p"', false)
        ->assertSee('id="setting-max-tokens"', false)
        ->assertSee('id="setting-num-ctx"', false)
        ->assertSee('id="setting-system-prompt"', false)
        ->assertSee('Check my device location (local only)')
        ->assertSee('Load Baguio City reference map (OpenStreetMap)')
        ->assertSee('PSA/NAMRIA Baguio barangay polygons')
        ->assertSee('id="location-toggle" aria-pressed="false"', false)
        ->assertSee('Location: Off')
        ->assertSee('id="location-panel-toggle"', false)
        ->assertSee('id="map-tile-status"', false)
        ->assertSee('id="chat-submit-status"', false)
        ->assertSee('data-starter-prompt="Recent USGS earthquake reports"', false)
        ->assertSee('href="https://earthquake.phivolcs.dost.gov.ph/"', false)
        ->assertSee('href="https://www.pagasa.dost.gov.ph/"', false)
        ->assertDontSee('name="barangay_id"', false)
        ->assertDontSee('name="language"', false)
        ->assertDontSee('16.4023')
        ->assertDontSee('server-test-token');
    assertComposerChoices($response, 'llm', true);

    Http::assertSent(fn (Request $request): bool => $request->url() === 'http://127.0.0.1:8001/api/v1/models'
        && $request->hasHeader('Authorization', 'Bearer server-test-token'));
});

test('a greeting is rendered without an evidence warning', function () {
    fakeChat([
        'answer' => 'Hi! Want help with a go-bag?',
        'response_type' => 'general_information',
        'evidence_status' => 'not_applicable',
    ]);

    $this->followingRedirects()->post('/chat', ['message' => 'Hello'])
        ->assertOk()
        ->assertSee('Hi! Want help with a go-bag?')
        ->assertDontSee('Insufficient evidence')
        ->assertDontSee('Out of scope');
});

test('chat enables web search on request, forwards optional location without persisting coordinates, and drops barangay_id', function () {
    $this->withSession(['sandig.settings' => ['answer_mode' => 'llm']]);
    fakeChat(['answer' => 'Pack water and a flashlight.']);

    $response = $this->post('/chat', $this->chatInput + [
        'barangay_id' => '1430300050',
        'web_off' => '0',
        'latitude' => 16.4023,
        'longitude' => 120.596,
        'accuracy' => 15,
    ]);

    $payload = lastChatPayload();
    expect($payload['message'])->toBe('How do I prepare?')
        ->and($payload['language'])->toBe('auto')
        ->and($payload['response_detail'])->toBe('standard')
        ->and($payload['conversation_id'])->toMatch('/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/')
        ->and($payload['allow_web_search'])->toBeTrue()
        ->and($payload['auto_web_search'])->toBeTrue()
        ->and($payload['history'])->toBe([])
        ->and($payload['temperature'])->toBe(0.4)
        ->and($payload['top_p'])->toBe(0.9)
        ->and($payload['max_tokens'])->toBe(512)
        ->and($payload['num_ctx'])->toBe(8192)
        ->and($payload['location'])->toBe([
            'latitude' => 16.4023,
            'longitude' => 120.596,
            'accuracy' => 15.0,
        ])
        ->and(array_key_exists('barangay_id', $payload))->toBeFalse();

    $response->assertStatus(303)->assertRedirect(route('chat.show', ['conversation' => $payload['conversation_id']]));

    Http::assertSent(fn (Request $request): bool => $request->hasHeader('Authorization', 'Bearer server-test-token'));

    $this->get(route('chat.show', ['conversation' => $payload['conversation_id']]))
        ->assertOk()
        ->assertSee('How do I prepare?')
        ->assertSee('Pack water and a flashlight.')
        ->assertSee('llama3.1:8b')
        ->assertSee('name="conversation_id" value="'.$payload['conversation_id'].'"', false)
        ->assertDontSee('16.4023')
        ->assertDontSee('120.596')
        ->assertDontSee('1430300050')
        ->assertDontSee('server-test-token');

    $stored = json_encode(session('sandig.conversations'));
    expect($stored)->not->toContain('16.4023')->not->toContain('120.596')->not->toContain('1430300050')->not->toContain('latitude');
});

test('legacy language and response detail values are still forwarded', function (string $language) {
    fakeChat();

    $this->post('/chat', ['message' => 'Paano maghanda?', 'language' => $language, 'response_detail' => 'brief'])->assertStatus(303);

    expect(lastChatPayload())->toMatchArray(['language' => $language, 'response_detail' => 'brief']);
})->with(['en', 'fil', 'auto']);

test('follow-up reuses the conversation id and forwards earlier turns as conversation memory', function () {
    $this->withSession(['sandig.settings' => ['answer_mode' => 'llm']]);
    fakeChat(['answer' => 'First answer about water storage.']);
    $this->post('/chat', ['message' => 'First question?'])->assertStatus(303);
    $id = lastChatPayload()['conversation_id'];

    $this->post('/chat', ['message' => 'Second question?', 'conversation_id' => $id])
        ->assertRedirect(route('chat.show', ['conversation' => $id]));

    $payload = lastChatPayload();
    expect($payload['conversation_id'])->toBe($id)
        ->and($payload['message'])->toBe('Second question?')
        ->and($payload['history'])->toBe([
            ['role' => 'user', 'content' => 'First question?'],
            ['role' => 'assistant', 'content' => 'First answer about water storage.'],
        ]);

    $this->get(route('chat.show', ['conversation' => $id]))
        ->assertOk()
        ->assertSeeInOrder(['First question?', 'First answer about water storage.', 'Second question?']);
});

test('web search switch off disables web search and is remembered until turned back on', function () {
    $this->withSession(['sandig.settings' => ['answer_mode' => 'llm']]);
    fakeChat();

    $this->post('/chat', $this->chatInput + ['web_off' => '1'])->assertStatus(303);
    expect(lastChatPayload())->toMatchArray(['allow_web_search' => false, 'auto_web_search' => false]);

    $response = $this->get('/')->assertOk();
    assertComposerChoices($response, 'llm', true);
    expect(session('sandig.settings')['web_off'])->toBeTrue();

    $this->post('/chat', $this->chatInput)->assertStatus(303);
    expect(lastChatPayload())->toMatchArray(['allow_web_search' => false, 'auto_web_search' => false]);

    $this->post('/chat', $this->chatInput + ['web_off' => '0'])->assertStatus(303);
    expect(lastChatPayload())->toMatchArray(['allow_web_search' => true, 'auto_web_search' => true]);
    expect(session('sandig.settings')['web_off'])->toBeFalse();
    assertComposerChoices($this->get('/')->assertOk(), 'llm', false);
});

test('streaming endpoint proxies NDJSON tokens, emits conversation metadata, and persists the reply', function () {
    $ndjson = implode("\n", [
        json_encode([
            'type' => 'meta',
            'response_type' => 'preparedness',
            'evidence_status' => 'not_applicable',
            'citations' => [],
            'web_search_used' => false,
            'language' => 'en',
            'checked_at' => null,
            'model' => 'llama3.1:8b',
        ]),
        json_encode(['type' => 'token', 'text' => 'Pack water ']),
        json_encode(['type' => 'token', 'text' => 'and a flashlight.']),
        json_encode(['type' => 'done', 'answer' => 'Pack water and a flashlight.']),
    ])."\n";

    Http::fake([
        '127.0.0.1:8001/api/v1/models' => Http::response(modelsReply()),
        '127.0.0.1:8001/api/v1/chat/stream' => Http::response($ndjson, 200, ['Content-Type' => 'application/x-ndjson']),
    ]);

    $response = $this->post('/chat/stream', [
        'message' => 'What goes in a kit?',
        'latitude' => 16.41,
        'longitude' => 120.59,
    ]);

    $response->assertOk();
    $lines = array_values(array_filter(array_map('trim', explode("\n", $response->streamedContent()))));
    $events = array_map(fn (string $line): array => json_decode($line, true), $lines);
    $types = array_column($events, 'type');

    expect($types)->toBe(['conversation', 'meta', 'token', 'token', 'done'])
        ->and($events[0]['title'])->toBe('What goes in a kit?')
        ->and($events[0]['delete_url'])->toBe(route('chat.destroy', ['conversation' => $events[0]['id']]))
        ->and($events[1]['model'])->toBe('llama3.1:8b')
        ->and($events[2]['text'])->toBe('Pack water ')
        ->and($events[3]['text'])->toBe('and a flashlight.')
        ->and($events[4]['answer'])->toBe('Pack water and a flashlight.');

    $conversationId = $events[0]['id'];
    $stored = session('sandig.conversations');
    expect($stored)->toHaveCount(1)
        ->and($stored[0]['id'])->toBe($conversationId)
        ->and($stored[0]['messages'][0]['content'])->toBe('What goes in a kit?')
        ->and($stored[0]['messages'][1]['content'])->toBe('Pack water and a flashlight.')
        ->and($stored[0]['messages'][1]['model'])->toBe('llama3.1:8b')
        ->and(json_encode($stored))->not->toContain('16.41')->not->toContain('120.59');
});

test('streaming endpoint fails cleanly on invalid input or backend error', function () {
    Http::fake(['127.0.0.1:8001/api/v1/chat/stream' => Http::response('boom', 503)]);

    $this->post('/chat/stream', ['message' => ''])->assertUnprocessable()->assertJsonStructure(['detail']);
    $this->post('/chat/stream', ['message' => 'Hello'])->assertServiceUnavailable()->assertJsonStructure(['detail']);
    expect(session('sandig.conversations'))->toBeNull();
});

test('streaming endpoint respects web_off=1 and disables upstream web search', function () {
    $this->withSession(['sandig.settings' => ['answer_mode' => 'llm']]);
    $ndjson = implode("\n", [
        json_encode([
            'type' => 'meta',
            'response_type' => 'general_information',
            'evidence_status' => 'not_applicable',
            'citations' => [],
            'web_search_used' => false,
            'language' => 'en',
            'checked_at' => null,
            'model' => 'llama3.1:8b',
        ]),
        json_encode(['type' => 'token', 'text' => 'Offline reply.']),
        json_encode(['type' => 'done', 'answer' => 'Offline reply.']),
    ])."\n";

    Http::fake([
        '127.0.0.1:8001/api/v1/models' => Http::response(modelsReply()),
        '127.0.0.1:8001/api/v1/chat/stream' => Http::response($ndjson, 200, ['Content-Type' => 'application/x-ndjson']),
    ]);

    $response = $this->post('/chat/stream', ['message' => 'Tell me about Baguio', 'web_off' => '1']);
    $response->assertOk();
    $response->streamedContent();

    $recorded = Http::recorded(fn (Request $r): bool => $r->url() === 'http://127.0.0.1:8001/api/v1/chat/stream');
    $sent = $recorded->last()[0]->data();

    expect($sent['allow_web_search'])->toBeFalse()
        ->and($sent['auto_web_search'])->toBeFalse()
        ->and(session('sandig.settings')['web_off'])->toBeTrue();
});

test('gps denied or no-location submission omits location cleanly on sync and stream', function () {
    $ndjson = implode("\n", [
        json_encode([
            'type' => 'meta',
            'response_type' => 'live_update',
            'evidence_status' => 'partially_supported',
            'citations' => [[
                'kind' => 'supplementary_live',
                'title' => 'Model-based weather estimate (Baguio City)',
                'publisher' => 'Open-Meteo',
                'url' => 'https://open-meteo.com/',
            ]],
            'web_search_used' => false,
            'language' => 'en',
            'checked_at' => '2026-11-24T06:00:00Z',
            'model' => 'llama3.1:8b',
        ]),
        json_encode(['type' => 'token', 'text' => 'Baguio weather fallback.']),
        json_encode(['type' => 'done', 'answer' => 'Baguio weather fallback.']),
    ])."\n";

    fakeChat(
        ['answer' => 'Baguio weather fallback.'],
        ['127.0.0.1:8001/api/v1/chat/stream' => Http::response($ndjson, 200, ['Content-Type' => 'application/x-ndjson'])]
    );

    $this->post('/chat', ['message' => 'What is the weather near me?'])->assertStatus(303);
    expect(array_key_exists('location', lastChatPayload()))->toBeFalse();

    $streamRes = $this->post('/chat/stream', ['message' => 'What is the weather near me?']);
    $streamRes->assertOk();
    $streamRes->streamedContent();

    $streamRecorded = Http::recorded(fn (Request $r): bool => $r->url() === 'http://127.0.0.1:8001/api/v1/chat/stream');
    expect(array_key_exists('location', $streamRecorded->last()[0]->data()))->toBeFalse();
});

test('conversations are isolated to the session that created them', function () {
    fakeChat();
    $this->post('/chat', $this->chatInput)->assertStatus(303);
    $id = lastChatPayload()['conversation_id'];
    $chatRequests = Http::recorded(fn (Request $r): bool => $r->url() === 'http://127.0.0.1:8001/api/v1/chat')->count();

    $this->flushSession();

    $this->get(route('chat.show', ['conversation' => $id]))->assertNotFound();
    $this->post('/chat', $this->chatInput + ['conversation_id' => $id])->assertNotFound();
    $this->delete(route('chat.destroy', ['conversation' => $id]))->assertNotFound();
    $this->get('/')->assertOk()->assertDontSee($id);

    expect(Http::recorded(fn (Request $r): bool => $r->url() === 'http://127.0.0.1:8001/api/v1/chat')->count())->toBe($chatRequests);
});

test('chats can be deleted individually or all at once with DELETE forms', function () {
    fakeChat();
    $this->post('/chat', ['message' => 'Keep me?'])->assertStatus(303);
    $first = lastChatPayload()['conversation_id'];
    $this->post('/chat', ['message' => 'Delete me?'])->assertStatus(303);
    $second = lastChatPayload()['conversation_id'];

    $this->get('/')
        ->assertSee('action="'.route('chat.destroy', ['conversation' => $second]).'"', false)
        ->assertSee('name="_method" value="DELETE"', false);

    $this->delete(route('chat.destroy', ['conversation' => $second]))->assertStatus(303)->assertRedirect(route('chat.index'));
    $this->get('/')->assertSee('Chat deleted.')->assertSee('Keep me?')->assertDontSee('Delete me?');
    $this->get(route('chat.show', ['conversation' => $second]))->assertNotFound();

    $this->delete(route('chat.destroyAll'))->assertStatus(303);
    $this->get('/')->assertSee('All chats deleted.')->assertDontSee('Keep me?');
    $this->get(route('chat.show', ['conversation' => $first]))->assertNotFound();
});

test('history retention is bounded by conversation count, message count, and age', function () {
    fakeChat();

    for ($i = 1; $i <= ConversationStore::MAX_CONVERSATIONS + 2; $i++) {
        $this->travel(10)->seconds();
        $this->post('/chat', ['message' => "Question {$i}"])->assertStatus(303);
    }
    expect(session('sandig.conversations'))->toHaveCount(ConversationStore::MAX_CONVERSATIONS);

    $id = lastChatPayload()['conversation_id'];
    for ($i = 0; $i < ConversationStore::MAX_MESSAGES; $i++) {
        $this->travel(10)->seconds();
        $this->post('/chat', ['message' => "Follow-up {$i}", 'conversation_id' => $id])->assertStatus(303);
    }
    $conversation = collect(session('sandig.conversations'))->firstWhere('id', $id);
    expect($conversation['messages'])->toHaveCount(ConversationStore::MAX_MESSAGES);

    $this->travel(ConversationStore::MAX_AGE_SECONDS + 60)->seconds();
    $this->get(route('chat.show', ['conversation' => $id]))->assertNotFound();
    expect(session('sandig.conversations'))->toBe([]);
});

test('settings update LM Studio model parameters and forward them for later questions', function () {
    fakeChat();

    $this->post(route('chat.settings'), [
        'response_detail' => 'detailed',
        'answer_mode' => 'llm',
        'model' => 'gemma3:4b',
        'temperature' => '0.75',
        'top_p' => '0.85',
        'max_tokens' => '1024',
        'num_ctx' => '8192',
        'system_prompt' => 'Speak concisely with numbered steps.',
    ])->assertStatus(303)->assertRedirect(route('chat.index'));

    $this->get('/')->assertSee('Model &amp; chat settings saved.', false);

    $this->post('/chat', $this->chatInput)->assertStatus(303);
    expect(lastChatPayload())->toMatchArray([
        'response_detail' => 'detailed',
        'model' => 'gemma3:4b',
        'temperature' => 0.75,
        'top_p' => 0.85,
        'max_tokens' => 1024,
        'num_ctx' => 8192,
        'system_prompt' => 'Speak concisely with numbered steps.',
    ]);

    $this->post(route('chat.settings'), ['response_detail' => 'invalid', 'temperature' => '99'])->assertStatus(303);
    expect(session('sandig.settings')['detail'])->toBe('detailed')
        ->and(session('sandig.settings')['temperature'])->toBe(0.75);
});

test('supported and partially supported responses render escaped citations and https links only', function (string $evidenceStatus, string $expectedHeading) {
    fakeChat([
        'answer' => 'Prepare an emergency go-bag <script>alert(1)</script>.',
        'evidence_status' => $evidenceStatus,
        'citations' => [
            [
                'kind' => 'indexed_document',
                'source_id' => 'ndrrmc-bag-2025',
                'version' => '2.0',
                'title' => '<b>Family Preparedness Guide</b>',
                'publisher' => 'NDRRMC',
                'url' => 'https://ndrrmc.gov.ph/guide?lang=en&ref=1',
                'page' => 14,
                'section' => 'Go-Bag Checklist',
                'publication_date' => '2025-03-01',
                'observed_at' => null,
                'passage' => 'Pack water and flashlight <img src=x onerror=alert(1)>.',
            ],
            [
                'kind' => 'indexed_document',
                'source_id' => 'unsafe-link-doc',
                'version' => '1.0',
                'title' => 'Unsafe Link Source',
                'publisher' => 'Agency',
                'url' => 'javascript:alert(1)',
                'page' => 2,
                'section' => null,
                'publication_date' => null,
                'observed_at' => null,
                'passage' => null,
            ],
            [
                'kind' => 'indexed_document',
                'source_id' => 'http-link-doc',
                'version' => '1.0',
                'title' => 'HTTP Link Source',
                'publisher' => 'Agency',
                'url' => 'http://insecure.example.com/doc',
                'page' => null,
                'section' => null,
                'publication_date' => null,
                'observed_at' => null,
                'passage' => null,
            ],
        ],
    ]);

    $this->followingRedirects()->post('/chat', ['message' => 'What goes in a <i>go-bag</i>?'])
        ->assertOk()
        ->assertSee($expectedHeading)
        ->assertSee('Cited sources (3)')
        ->assertSee('What goes in a <i>go-bag</i>?')
        ->assertDontSee('What goes in a <i>go-bag</i>?', false)
        ->assertSee('Prepare an emergency go-bag <script>alert(1)</script>.')
        ->assertDontSee('<script>alert(1)</script>', false)
        ->assertSee('<b>Family Preparedness Guide</b>')
        ->assertDontSee('<b>Family Preparedness Guide</b>', false)
        ->assertSee('Indexed document')
        ->assertSee('NDRRMC')
        ->assertSee('ndrrmc-bag-2025')
        ->assertSee('2.0')
        ->assertSee('Go-Bag Checklist')
        ->assertSee('14')
        ->assertSee('2025-03-01')
        ->assertSee('Pack water and flashlight <img src=x onerror=alert(1)>.')
        ->assertDontSee('<img src=x onerror=alert(1)>', false)
        ->assertSee('href="https://ndrrmc.gov.ph/guide?lang=en&amp;ref=1"', false)
        ->assertSee('rel="noopener noreferrer"', false)
        ->assertDontSee('javascript:alert(1)', false)
        ->assertDontSee('http://insecure.example.com/doc', false)
        ->assertDontSee('server-test-token');
})->with([
    'supported' => ['supported', 'Supported by cited sources'],
    'partially_supported' => ['partially_supported', 'Partially supported'],
]);

test('emergency response is announced as an alert with a call action and open references', function () {
    fakeChat([
        'answer' => 'Backend emergency notice text.',
        'response_type' => 'emergency',
        'evidence_status' => 'emergency',
        'citations' => [
            [
                'kind' => 'indexed_document',
                'source_id' => null,
                'version' => null,
                'title' => 'Baguio Emergency Reference',
                'publisher' => 'City DRRMO',
                'url' => 'https://baguio.gov.ph/emergency',
                'page' => null,
                'section' => 'Emergency Contacts',
                'publication_date' => null,
                'observed_at' => null,
                'passage' => 'Curated reference excerpt.',
            ],
            [
                'kind' => 'indexed_document',
                'source_id' => 'baguio-evac-2025',
                'version' => '1.0',
                'title' => 'Indexed Evacuation Manual',
                'publisher' => 'City DRRMO',
                'url' => null,
                'page' => 5,
                'section' => null,
                'publication_date' => null,
                'observed_at' => null,
                'passage' => null,
            ],
        ],
    ]);

    $response = $this->post('/chat', ['message' => 'My house is flooding now']);
    $id = lastChatPayload()['conversation_id'];
    $response->assertRedirect(route('chat.show', ['conversation' => $id]));

    $this->get(route('chat.show', ['conversation' => $id]))
        ->assertOk()
        ->assertSee('role="alert" aria-live="assertive"', false)
        ->assertSee('Emergency')
        ->assertSee('Call 911')
        ->assertSee('References (2)')
        ->assertSee('Backend emergency notice text.')
        ->assertSee('Curated emergency reference')
        ->assertSee('Indexed document')
        ->assertSee('Baguio Emergency Reference')
        ->assertSee('Curated reference excerpt.')
        ->assertSee('href="https://baguio.gov.ph/emergency"', false)
        ->assertDontSee('server-test-token');

    $this->get(route('chat.show', ['conversation' => $id]))
        ->assertOk()
        ->assertDontSee('aria-live="assertive"', false)
        ->assertSee('Backend emergency notice text.');
});

test('out of scope response renders safely without claiming cited evidence', function () {
    fakeChat([
        'answer' => 'This question is outside disaster preparedness.',
        'response_type' => 'refusal',
        'evidence_status' => 'out_of_scope',
    ]);

    $this->followingRedirects()->post('/chat', $this->chatInput)
        ->assertOk()
        ->assertSee('Out of scope')
        ->assertSee('This question is outside disaster preparedness.')
        ->assertDontSee('Cited sources')
        ->assertDontSee('server-test-token');
});

test('insufficient evidence with fallback links labels them as not evidence and supports curated guidance', function () {
    fakeChat([
        'answer' => '<strong>Not verified</strong>',
        'response_type' => 'refusal',
        'evidence_status' => 'insufficient_evidence',
        'citations' => [[
            'kind' => 'curated_guidance',
            'source_id' => 'curated-go-bag',
            'version' => '1',
            'title' => 'General Go-Bag Guidance',
            'publisher' => 'SANDIG reviewed guidance',
            'url' => 'https://www.pagasa.dost.gov.ph/',
            'page' => null,
            'section' => null,
            'publication_date' => null,
            'observed_at' => null,
            'passage' => null,
        ]],
    ]);

    $this->followingRedirects()->post('/chat', $this->chatInput)
        ->assertOk()
        ->assertSee('Insufficient evidence')
        ->assertSee('Related links (not evidence for this answer) (1)')
        ->assertSee('Curated general guidance')
        ->assertSee('General Go-Bag Guidance')
        ->assertDontSee('Cited sources')
        ->assertSee('<strong>Not verified</strong>')
        ->assertDontSee('<strong>Not verified</strong>', false);
});

test('a bundled preparedness citation is displayed separately from indexed and emergency sources', function () {
    fakeChat([
        'evidence_status' => 'partially_supported',
        'citations' => [[
            'kind' => 'curated_guidance',
            'title' => 'Emergency Supply Kit',
            'publisher' => 'FEMA Ready Campaign',
            'url' => 'https://www.ready.gov/build-a-kit',
        ]],
    ]);

    $this->followingRedirects()->post('/chat', $this->chatInput)
        ->assertOk()->assertSee('Curated general guidance')->assertDontSee('Curated emergency reference');
});

test('invalid input is neither displayed nor forwarded', function () {
    Http::fake();

    $this->post('/chat', ['message' => 'private question', 'language' => 'invalid'])
        ->assertUnprocessable()->assertSee('Unable to submit question')->assertDontSee('private question')->assertDontSee('server-test-token');
    $this->post('/chat', ['message' => 'private question', 'conversation_id' => 'not-a-uuid'])
        ->assertUnprocessable()->assertDontSee('private question');
    $this->post('/chat', ['message' => ''])->assertUnprocessable();

    Http::assertNothingSent();
});

test('missing service token fails visibly without a backend request', function () {
    config(['services.sandig.token' => '']);
    Http::fake();

    $this->post('/chat', $this->chatInput)->assertServiceUnavailable()->assertSee('SANDIG cannot answer right now');
    Http::assertNothingSent();
});

test('unavailable or malformed upstream replies fail closed with a generic 503', function (int $status, array $body) {
    Http::fake(['127.0.0.1:8001/api/v1/chat' => Http::response($body, $status)]);

    $this->post('/chat', $this->chatInput + ['web_off' => '1'])
        ->assertServiceUnavailable()
        ->assertSee('SANDIG cannot answer right now')
        ->assertDontSee('upstream detail')
        ->assertDontSee('server-test-token');

    expect(session('sandig.conversations'))->toBeNull();
})->with([
    'incomplete 200' => [200, ['answer' => 'upstream detail']],
    'redirect' => [302, ['answer' => 'upstream detail']],
    'unauthorized' => [401, ['answer' => 'upstream detail']],
    'server error' => [500, ['answer' => 'upstream detail']],
    'unknown evidence status' => [200, chatReply(['answer' => 'upstream detail', 'evidence_status' => 'invented_status'])],
    'unknown response type' => [200, chatReply(['answer' => 'upstream detail', 'response_type' => 'invented_type'])],
    'emergency status mismatch' => [200, chatReply(['answer' => 'upstream detail', 'response_type' => 'refusal', 'evidence_status' => 'emergency'])],
    'web search used while web is off' => [200, chatReply(['answer' => 'upstream detail', 'web_search_used' => true])],
    'supported without citations' => [200, chatReply(['answer' => 'upstream detail', 'evidence_status' => 'supported'])],
    'partially supported without citations' => [200, chatReply(['answer' => 'upstream detail', 'evidence_status' => 'partially_supported'])],
    'web citation without web search' => [200, chatReply(['answer' => 'upstream detail', 'evidence_status' => 'supported', 'citations' => [['kind' => 'web_search', 'title' => 'Web Page', 'publisher' => 'Example']]])],
    'unknown citation kind' => [200, chatReply(['answer' => 'upstream detail', 'evidence_status' => 'supported', 'citations' => [['kind' => 'invented_kind', 'title' => 'Unknown', 'publisher' => 'Example']]])],
    'invalid citation page' => [200, chatReply(['answer' => 'upstream detail', 'evidence_status' => 'supported', 'citations' => [['kind' => 'indexed_document', 'source_id' => 'doc-1', 'title' => 'Guide', 'publisher' => 'Agency', 'page' => 0]]])],
    'citation missing publisher' => [200, chatReply(['answer' => 'upstream detail', 'evidence_status' => 'supported', 'citations' => [['kind' => 'indexed_document', 'source_id' => 'doc-1', 'title' => 'Guide', 'publisher' => '']]])],
]);

test('an upstream search result is rejected on routes that must not search', function (string $type, string $status) {
    fakeChat(['response_type' => $type, 'evidence_status' => $status, 'web_search_used' => true]);

    $this->post('/chat', $this->chatInput)->assertServiceUnavailable();
    expect(session('sandig.conversations'))->toBeNull();
})->with([
    ['emergency', 'emergency'],
    ['refusal', 'out_of_scope'],
]);

test('connection failure is visible, keeps the question for retry, and does not save it', function () {
    Http::fake(['127.0.0.1:8001/api/v1/chat' => Http::failedConnection('private transport detail')]);

    $this->post('/chat', $this->chatInput)
        ->assertServiceUnavailable()
        ->assertSee('role="alert"', false)
        ->assertSee('>How do I prepare?</textarea>', false)
        ->assertSee('It was not saved to your chat history.')
        ->assertDontSee('private transport detail')
        ->assertDontSee('server-test-token');

    expect(session('sandig.conversations'))->toBeNull();
});

test('official and supplementary live feeds render distinctly', function () {
    fakeChat([
        'answer' => 'Latest observations summary.',
        'response_type' => 'live_update',
        'evidence_status' => 'partially_supported',
        'citations' => [
            [
                'kind' => 'official_live',
                'source_id' => null,
                'version' => null,
                'title' => 'PAGASA Tropical Cyclone Bulletin',
                'publisher' => 'PAGASA',
                'url' => 'https://bagong.pagasa.dost.gov.ph/bulletin',
                'page' => null,
                'section' => 'Northern Luzon',
                'publication_date' => null,
                'observed_at' => '2026-11-23T14:00:00Z',
                'passage' => 'Signal No. 1 advisory text.',
            ],
            [
                'kind' => 'supplementary_live',
                'source_id' => null,
                'version' => null,
                'title' => 'Open-Meteo Rainfall Reading',
                'publisher' => 'Open-Meteo',
                'url' => 'https://open-meteo.com/baguio',
                'page' => null,
                'section' => null,
                'publication_date' => null,
                'observed_at' => '2026-11-23T14:05:00Z',
                'passage' => 'Observed rainfall 12mm/hr.',
            ],
        ],
        'checked_at' => '2026-11-23T14:10:00Z',
    ]);

    $this->followingRedirects()->post('/chat', $this->chatInput)
        ->assertOk()
        ->assertSee('Checked: 2026-11-23T14:10:00Z')
        ->assertSee('Official live feed')
        ->assertSee('2026-11-23T14:00:00Z')
        ->assertSee('href="https://bagong.pagasa.dost.gov.ph/bulletin"', false)
        ->assertSee('Supplementary live feed')
        ->assertSee('2026-11-23T14:05:00Z')
        ->assertSee('href="https://open-meteo.com/baguio"', false)
        ->assertDontSee('External web search contacted for this request:');
});

test('external search results are labelled and escaped', function () {
    $this->withSession(['sandig.settings' => ['answer_mode' => 'llm']]);
    fakeChat([
        'citations' => [
            [
                'kind' => 'web_search',
                'source_id' => null,
                'version' => null,
                'title' => '<b>External News Link</b>',
                'publisher' => 'Example News',
                'url' => 'http://insecure-web-result.example.com/article',
                'page' => null,
                'section' => null,
                'publication_date' => null,
                'observed_at' => null,
                'passage' => 'External snippet <script>alert(1)</script>.',
            ],
        ],
        'web_search_used' => true,
    ]);

    $this->followingRedirects()->post('/chat', $this->chatInput + ['web_off' => '0'])
        ->assertOk()
        ->assertSee('External web search contacted for this request:')
        ->assertSee('external links/search results, not verified guidance')
        ->assertSee('External web search')
        ->assertSee('<b>External News Link</b>')
        ->assertDontSee('<b>External News Link</b>', false)
        ->assertDontSee('<script>alert(1)</script>', false)
        ->assertDontSee('http://insecure-web-result.example.com/article', false)
        ->assertDontSee('server-test-token');
});

test('the answer language is marked on the rendered response', function () {
    fakeChat(['answer' => 'Maghanda ng inuming tubig.', 'language' => 'fil']);

    $this->followingRedirects()->post('/chat', $this->chatInput)
        ->assertOk()
        ->assertSee('lang="fil"', false)
        ->assertSee('Maghanda ng inuming tubig.');
});

test('automatic web search may report web_search_used with the external notice', function () {
    $this->withSession(['sandig.settings' => ['answer_mode' => 'llm', 'web_off' => false]]);
    fakeChat([
        'answer' => 'No verified or external web results were found.',
        'response_type' => 'refusal',
        'web_search_used' => true,
        'checked_at' => '2026-11-23T14:15:00Z',
    ]);

    $this->followingRedirects()->post('/chat', $this->chatInput)
        ->assertOk()
        ->assertSee('External web search contacted for this request:')
        ->assertSee('Checked: 2026-11-23T14:15:00Z')
        ->assertDontSee('server-test-token');
});

test('chat rate limit stops additional backend requests', function () {
    Http::fake(['127.0.0.1:8001/api/v1/chat' => Http::response('', 503)]);

    for ($attempt = 0; $attempt < 20; $attempt++) {
        $this->post('/chat', $this->chatInput)->assertServiceUnavailable();
    }
    $this->post('/chat', $this->chatInput)->assertTooManyRequests();
    Http::assertSentCount(20);
});

test('document readiness shows an actionable missing-index state without exposing paths or credentials', function () {
    fakeChat([], ['127.0.0.1:8001/api/v1/knowledge/status' => Http::response(knowledgeReply([
        'ready' => false, 'status' => 'index_missing', 'indexed_documents' => 0, 'chunk_count' => 0,
        'message' => 'Index the local documents before using Document RAG.',
        'private_path' => '/private/operator/confidential.pdf',
    ]))]);

    $this->get('/')->assertOk()->assertSee('Document RAG needs attention')
        ->assertSee('Index the local documents before using Document RAG.')
        ->assertDontSee('/private/operator/confidential.pdf')->assertDontSee('server-test-token');

    Http::assertSent(fn (Request $request): bool => $request->url() === 'http://127.0.0.1:8001/api/v1/knowledge/status'
        && $request->hasHeader('Authorization', 'Bearer server-test-token'));
});

test('knowledge status failure leaves the chat available with a clear local-service message', function () {
    fakeChat([], ['127.0.0.1:8001/api/v1/knowledge/status' => Http::failedConnection()]);

    $this->get('/')->assertOk()->assertSee('Knowledge status is unavailable.')
        ->assertSee('id="chat-form"', false);
});

test('interrupted and invalid streams emit an error and never save a completed exchange', function (string $failure) {
    $meta = ['type' => 'meta', 'response_type' => 'preparedness', 'evidence_status' => 'not_applicable',
        'citations' => [], 'web_search_used' => false, 'language' => 'en', 'model' => 'test-model'];
    $token = ['type' => 'token', 'text' => 'Incomplete guidance.'];
    $events = match ($failure) {
        'error' => [$meta, $token, ['type' => 'error', 'detail' => 'The local model stopped.']],
        'invalid-meta' => [[...$meta, 'evidence_status' => 'supported'], $token, ['type' => 'done', 'answer' => 'Incomplete guidance.']],
        'missing-meta' => [$token, ['type' => 'done', 'answer' => 'Incomplete guidance.']],
        'empty-done' => [$meta, $token, ['type' => 'done', 'answer' => '']],
        default => [$meta, $token],
    };
    $body = implode("\n", array_map(fn (array $event): string => json_encode($event), $events))."\n";
    Http::fake(['127.0.0.1:8001/api/v1/chat/stream' => Http::response($body, 200)]);

    $response = $this->post('/chat/stream', ['message' => 'What should I prepare?']);
    $response->assertOk();
    $lines = array_filter(explode("\n", trim($response->streamedContent())));
    $output = array_map(fn (string $line): array => json_decode($line, true), $lines);
    $types = array_column($output, 'type');

    expect($types)->toContain('error')->not->toContain('done');
    expect(session('sandig.conversations', []))->toBe([]);
    expect(session('sandig.pending_streams', []))->toBe([]);
    if (in_array($failure, ['invalid-meta', 'missing-meta'], true)) {
        expect($types)->not->toContain('token');
    }
})->with(['early-eof', 'error', 'invalid-meta', 'missing-meta', 'empty-done']);

test('streaming preserves page citations and local source qualifications on reload', function () {
    $meta = ['type' => 'meta', 'response_type' => 'preparedness', 'evidence_status' => 'partially_supported',
        'citations' => [['kind' => 'indexed_document', 'source_id' => 'local-plan', 'title' => 'Local planning reference',
            'publisher' => 'Planning office', 'page' => 12, 'section' => 'Preparedness', 'version' => '2015',
            'passage' => 'Maintain an evacuation plan.', 'historical' => true, 'confidential' => true,
            'verification_status' => 'local', 'source_type' => 'document', 'source_note' => 'Use within the academic project.']],
        'web_search_used' => false, 'language' => 'en', 'model' => 'test-model'];
    $body = implode("\n", array_map(fn (array $event): string => json_encode($event), [
        $meta, ['type' => 'token', 'text' => 'Maintain an evacuation plan. [1]'],
        ['type' => 'done', 'answer' => 'Maintain an evacuation plan. [1]'],
    ]))."\n";
    fakeChat([], ['127.0.0.1:8001/api/v1/chat/stream' => Http::response($body, 200)]);

    $response = $this->post('/chat/stream', ['message' => 'What does the local plan recommend?']);
    $output = $response->streamedContent();
    $saved = session('sandig.conversations')[0];

    expect($output)->toContain('"page":12', '"historical":true', '"confidential":true');
    expect($saved['messages'][1]['citations'][0])->toMatchArray(['page' => 12, 'section' => 'Preparedness', 'historical' => true, 'verification_status' => 'local']);
    $this->get(route('chat.show', ['conversation' => $saved['id']]))->assertOk()
        ->assertSee('Page:')->assertSee('12')->assertSee('Local reference · not independently verified')
        ->assertSee('Historical reference; not a current warning.')
        ->assertSee('Private source · share only with permission.')->assertSee('Maintain an evacuation plan.');
});

test('stream completion preserves newer settings and another completed chat', function () {
    $body = json_encode(['type' => 'meta', 'response_type' => 'general_information', 'evidence_status' => 'not_applicable', 'citations' => [], 'web_search_used' => false])."\n"
        .json_encode(['type' => 'token', 'text' => 'A completed answer.'])."\n"
        .json_encode(['type' => 'done', 'answer' => 'A completed answer.'])."\n";
    Http::fake(['127.0.0.1:8001/api/v1/chat/stream' => Http::response($body, 200)]);
    $response = $this->post('/chat/stream', ['message' => 'First tab question']);
    $otherSession = clone app('session')->driver();
    $otherSession->flush();
    $otherSession->start();
    $otherStore = new ConversationStore($otherSession);
    $otherStore->saveSettings('detailed', false);
    $otherStore->recordExchange('11111111-1111-4111-8111-111111111111', 'Second tab question', chatReply());
    $otherSession->save();

    $output = $response->streamedContent();

    expect($output)->toContain('"type":"done"');
    expect(session('sandig.conversations'))->toHaveCount(2);
    expect((new ConversationStore(session()->driver()))->settings())->toMatchArray(['detail' => 'detailed', 'web_off' => false]);
});

test('deleting chats cancels an open stream so it cannot restore history', function () {
    $body = json_encode(['type' => 'meta', 'response_type' => 'general_information', 'evidence_status' => 'not_applicable', 'citations' => [], 'web_search_used' => false])."\n"
        .json_encode(['type' => 'token', 'text' => 'An answer to discard.'])."\n"
        .json_encode(['type' => 'done', 'answer' => 'An answer to discard.'])."\n";
    Http::fake(['127.0.0.1:8001/api/v1/chat/stream' => Http::response($body, 200)]);
    $response = $this->post('/chat/stream', ['message' => 'Question being answered']);
    $otherSession = clone app('session')->driver();
    $otherSession->flush();
    $otherSession->start();
    (new ConversationStore($otherSession))->clear();
    $otherSession->save();

    $output = $response->streamedContent();

    expect($output)->toContain('"type":"error"')->not->toContain('"type":"done"');
    expect(session('sandig.conversations', []))->toBe([]);
});

test('catalog requests do not consume the separate chat quota', function () {
    fakeChat([], ['127.0.0.1:8001/api/v1/sources*' => Http::response(['items' => [], 'next_cursor' => null])]);
    for ($attempt = 0; $attempt < 20; $attempt++) {
        $this->get('/sources')->assertOk();
    }

    $this->post('/chat', ['message' => 'My first chat question'])->assertStatus(303);

    Http::assertSent(fn (Request $request): bool => $request->url() === 'http://127.0.0.1:8001/api/v1/chat');
});

test('source quotes maps and worksheet rows survive normal and streaming submissions and reload', function (bool $streaming) {
    $reply = richEvidenceReply();
    fakeChat($reply, ['127.0.0.1:8001/api/v1/chat/stream' => Http::response(richEvidenceStream($reply))]);

    if ($streaming) {
        $response = $this->post('/chat/stream', ['message' => 'Show the source evidence.']);
        $response->assertOk();
        $output = $response->streamedContent();
        $events = array_map(fn (string $line): array => json_decode($line, true), array_filter(explode("\n", $output)));
        $meta = collect($events)->firstWhere('type', 'meta');
        foreach (['source_quotes', 'maps', 'worksheet_results'] as $field) {
            expect($meta[$field])->toBe($reply[$field]);
        }
        expect(array_column($events, 'type'))->toContain('done')->not->toContain('error');
    } else {
        $this->post('/chat', ['message' => 'Show the source evidence.'])->assertStatus(303);
    }

    $saved = session('sandig.conversations')[0];
    foreach (['source_quotes', 'maps', 'worksheet_results'] as $field) {
        expect($saved['messages'][1][$field])->toBe($reply[$field]);
    }
    expect($saved['messages'][1]['citations'][1]['verification_status'])->toBe('unverified');
    $this->get(route('chat.show', ['conversation' => $saved['id']]))->assertOk()
        ->assertSee('Exact source quotes')->assertSee('Copy quote')->assertSee('Copy search phrase')->assertSee('Ctrl+F or Cmd+F')
        ->assertSee('href="/knowledge/documents/sample-plan#page=12"', false)
        ->assertSee('href="/knowledge/documents/sample-workbook"', false)->assertSee('Download XLSX')
        ->assertSee('src="/knowledge/maps/landslide"', false)->assertSee('Enlarge map')
        ->assertSee('Worksheet results (1)')->assertSee('Low (provisional)')->assertSee('Needs validation. Exact qualifier retained.')
        ->assertSee('Classroom worksheet')->assertDontSee('Local worksheet · unverified source data')
        ->assertSee('href="#answer-1-citation-2"', false)->assertSee('id="answer-1-citation-2"', false)
        ->assertDontSee('server-test-token');
})->with(['normal form' => false, 'stream' => true]);

test('rich evidence is escaped and local file links cannot use an upstream URL', function () {
    $reply = richEvidenceReply();
    $reply['source_quotes'][0]['text'] = 'Exact <script>alert(1)</script> unverified phrase.';
    $reply['source_quotes'][0]['search_text'] = '<script>alert(1)</script>';
    $reply['maps'][0]['title'] = '<img src=x onerror=alert(1)>';
    $reply['maps'][0]['alt'] = '" onerror="alert(1)';
    $reply['maps'][0]['url'] = 'https://example.invalid/private-map';
    $reply['worksheet_results'][0]['value'] = '<svg onload=alert(1)> Low (provisional)';
    fakeChat($reply);

    $this->followingRedirects()->post('/chat', ['message' => 'Show supplied evidence.'])->assertOk()
        ->assertSee('Exact &lt;script&gt;alert(1)&lt;/script&gt; unverified phrase.', false)
        ->assertSee('&lt;svg onload=alert(1)&gt; Low (provisional)', false)
        ->assertDontSee('<script>alert(1)</script>', false)->assertDontSee('<img src=x onerror=', false)
        ->assertDontSee('https://example.invalid/private-map', false);
});

test('validated map-only responses can be partially supported without document citations', function (bool $streaming) {
    $reply = richEvidenceReply();
    $reply['answer'] = 'Read the supplied map and its qualification.';
    $reply['citations'] = [];
    $reply['source_quotes'] = [];
    $reply['worksheet_results'] = [];
    fakeChat($reply, ['127.0.0.1:8001/api/v1/chat/stream' => Http::response(richEvidenceStream($reply))]);

    if ($streaming) {
        $response = $this->post('/chat/stream', ['message' => 'Show the landslide map.']);
        expect($response->streamedContent())->toContain('"type":"done"')->not->toContain('"type":"error"');
    } else {
        $this->post('/chat', ['message' => 'Show the landslide map.'])->assertStatus(303);
    }
    $saved = session('sandig.conversations')[0];
    expect($saved['messages'][1]['maps'])->toBe($reply['maps']);
    $this->get(route('chat.show', ['conversation' => $saved['id']]))->assertOk()
        ->assertSee('src="/knowledge/maps/landslide"', false)->assertSee('Reference only; no current warning is inferred.');
})->with(['normal form' => false, 'stream' => true]);

test('malformed rich evidence never forwards tokens or saves a completed reply', function (string $failure) {
    $reply = richEvidenceReply();
    switch ($failure) {
        case 'quote citation': $reply['source_quotes'][0]['citation'] = 3;
            break;
        case 'quote phrase': $reply['source_quotes'][0]['search_text'] = 'Invented source wording';
            break;
        case 'map id': $reply['maps'][0]['id'] = '../private';
            break;
        case 'duplicate maps': $reply['maps'][] = $reply['maps'][0];
            break;
        case 'row source': $reply['worksheet_results'][0]['source_id'] = 'another-workbook';
            break;
        case 'row citation': $reply['worksheet_results'][0]['citation'] = 1;
            break;
        case 'oversized value': $reply['worksheet_results'][0]['value'] = str_repeat('x', 1001);
            break;
        case 'too many rows': $reply = worksheetReply(130);
            break;
        case 'metadata size': $reply['citations'][0]['passage'] = str_repeat('x', 1048576);
            break;
    }
    Http::fake(['127.0.0.1:8001/api/v1/chat/stream' => Http::response(richEvidenceStream($reply))]);

    $response = $this->post('/chat/stream', ['message' => 'Show supplied evidence.']);
    $response->assertOk();
    $output = $response->streamedContent();

    expect($output)->toContain('"type":"error"')->not->toContain('"type":"token"', '"type":"done"');
    expect(session('sandig.conversations', []))->toBe([]);
})->with(['quote citation', 'quote phrase', 'map id', 'duplicate maps', 'row source', 'row citation', 'oversized value', 'too many rows', 'metadata size']);

test('all 129 worksheet results and complete qualifications survive a large stream and reload', function () {
    $reply = worksheetReply();
    $body = richEvidenceStream($reply);
    expect(strlen($body))->toBeGreaterThan(262144);
    fakeChat([], ['127.0.0.1:8001/api/v1/chat/stream' => Http::response($body)]);

    $response = $this->post('/chat/stream', ['message' => 'List the worksheet results.']);
    expect($response->streamedContent())->toContain('"type":"done"')->not->toContain('"type":"error"');
    $saved = session('sandig.conversations')[0];
    expect($saved['messages'][1]['citations'])->toHaveCount(129);
    expect($saved['messages'][1]['worksheet_results'])->toBe($reply['worksheet_results']);
    expect($saved['messages'][1]['citations'][128]['passage'])->toBe($reply['citations'][128]['passage']);
    $this->get(route('chat.show', ['conversation' => $saved['id']]))->assertOk()
        ->assertSee('Worksheet results (129)')->assertSee('Sample 129')->assertSee('Row 130 [129]')
        ->assertSee('id="answer-1-citation-129"', false)->assertSee('Keep the complete final qualification.');
});

test('rich history stays within its byte budget while retaining the complete latest worksheet response', function () {
    $reply = worksheetReply(129, true);
    fakeChat($reply);
    $id = null;
    for ($turn = 1; $turn <= 9; $turn++) {
        $this->post('/chat', array_filter(['message' => 'Worksheet request '.$turn, 'conversation_id' => $id]))->assertStatus(303);
        $id = session('sandig.conversations')[0]['id'];
    }

    $history = session('sandig.conversations');
    $messages = $history[0]['messages'];
    expect(strlen(json_encode($history, JSON_UNESCAPED_UNICODE)))->toBeLessThanOrEqual(ConversationStore::MAX_HISTORY_BYTES);
    expect(count($messages))->toBeLessThan(18);
    expect($messages[count($messages) - 2]['content'])->toBe('Worksheet request 9');
    expect($messages[count($messages) - 1]['worksheet_results'])->toBe($reply['worksheet_results']);
});

test('citations render in collapsed dropdowns grouped into Local sources and Online sources', function () {
    fakeChat([
        'answer' => 'Summary answer.',
        'web_search_used' => true,
        'citations' => [
            [
                'kind' => 'indexed_document',
                'source_id' => 'baguio-ldrrm-plan',
                'version' => '2023-2025',
                'title' => 'Baguio LDRRM Plan 2023-2025',
                'publisher' => 'City Government of Baguio / CDRRMC',
                'url' => null,
                'page' => 30,
                'section' => 'Table 1.12',
                'publication_date' => null,
                'observed_at' => null,
                'passage' => 'List of hospitals in Baguio City.',
                'historical' => true,
                'confidential' => false,
                'source_type' => 'document',
                'verification_status' => 'local',
                'source_note' => null,
            ],
            [
                'kind' => 'web_search',
                'source_id' => null,
                'version' => null,
                'title' => 'PAGASA Advisories',
                'publisher' => 'DOST-PAGASA',
                'url' => 'https://www.pagasa.dost.gov.ph/',
                'page' => null,
                'section' => null,
                'publication_date' => null,
                'observed_at' => null,
                'passage' => null,
                'historical' => false,
                'confidential' => false,
                'source_type' => 'document',
                'verification_status' => 'approved',
                'source_note' => null,
            ],
        ],
        'source_quotes' => [
            ['citation' => 1, 'text' => 'List of hospitals in Baguio City.', 'search_text' => 'List of hospitals in Baguio City.'],
        ],
    ]);

    $this->followingRedirects()->post('/chat', ['message' => 'Hospitals in Baguio', 'web_off' => '0'])
        ->assertOk()
        ->assertSee('1 Local · 1 Online')
        ->assertSee('data-source-group="local"', false)
        ->assertSee('data-source-group="online"', false)
        ->assertSee('Local sources')
        ->assertSee('Online sources')
        ->assertSee('Exact source quotes (1)')
        ->assertDontSee('class="group/sources mt-4 rounded-xl border border-slate-200 bg-white" open', false);
});
