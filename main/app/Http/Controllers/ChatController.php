<?php

namespace App\Http\Controllers;

use App\Services\ConversationStore;
use App\Services\KnowledgeEvidence;
use Illuminate\Contracts\Session\Session;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Validator;
use Illuminate\Support\Str;
use Symfony\Component\HttpFoundation\StreamedResponse;

class ChatController extends Controller
{
    /**
     * @var list<string>
     */
    private const array EVIDENCE_STATUSES = [
        'emergency',
        'out_of_scope',
        'not_applicable',
        'insufficient_evidence',
        'partially_supported',
        'supported',
    ];

    /**
     * @var list<string>
     */
    private const array RESPONSE_TYPES = [
        'preparedness',
        'hazard_assessment',
        'live_update',
        'general_information',
        'refusal',
        'emergency',
    ];

    /**
     * @var list<string>
     */
    private const array CITATION_KINDS = [
        'indexed_document',
        'curated_guidance',
        'official_live',
        'supplementary_live',
        'web_search',
    ];

    private const string LATEST_FLASH = 'sandig.latest';

    private const string STATUS_FLASH = 'sandig.status';

    public function index(Request $request): Response
    {
        return $this->render($request, null);
    }

    public function show(Request $request, string $conversation): Response
    {
        $found = $this->store($request)->find($conversation);
        abort_if($found === null, 404);

        return $this->render($request, $found);
    }

    public function submit(Request $request): Response|RedirectResponse
    {
        if (! app()->runningUnitTests() && function_exists('set_time_limit')) {
            @set_time_limit(180);
        }

        $store = $this->store($request);
        $prepared = $this->validateAndBuildUpstreamPayload($request, $store);
        if (isset($prepared['error'])) {
            return $this->render($request, null, ['inputError' => $prepared['error']], 422);
        }

        $existing = $prepared['existing'];
        $conversationId = $prepared['conversationId'];
        $webOff = $prepared['webOff'];
        $allowWebSearch = $prepared['allowWebSearch'];

        $failure = fn (): Response => $this->render($request, $existing, [
            'unavailable' => true,
            'retryMessage' => $prepared['message'],
        ], 503);

        $token = config('services.sandig.token');
        if (! is_string($token) || $token === '') {
            return $failure();
        }

        try {
            if (! app()->runningUnitTests() && function_exists('set_time_limit')) {
                @set_time_limit(240);
            }
            $upstream = Http::acceptJson()->withToken($token)->withoutRedirecting()
                ->withOptions(['proxy' => ''])->connectTimeout(3)->timeout($prepared['payload']['answer_mode'] === 'rag' ? 210 : 90)
                ->post('http://127.0.0.1:8001/api/v1/chat', $prepared['payload']);
        } catch (ConnectionException) {
            return $failure();
        }

        if ($upstream->status() !== 200) {
            return $failure();
        }

        $parsed = $this->parseChatPayload($upstream->json(), $allowWebSearch);
        if ($parsed === null) {
            return $failure();
        }

        $store->recordExchange($conversationId, $prepared['message'], [
            ...$parsed,
            'web_mode' => $webOff ? 'off' : 'auto',
        ]);
        $request->session()->flash(self::LATEST_FLASH, $conversationId);

        return redirect()->route('chat.show', ['conversation' => $conversationId], 303);
    }

    public function stream(Request $request): JsonResponse|StreamedResponse
    {
        if (! app()->runningUnitTests() && function_exists('set_time_limit')) {
            @set_time_limit(240);
        }

        $store = $this->store($request);
        $prepared = $this->validateAndBuildUpstreamPayload($request, $store);
        if (isset($prepared['error'])) {
            return response()->json(['detail' => $prepared['error']], 422);
        }

        $token = config('services.sandig.token');
        if (! is_string($token) || $token === '') {
            return response()->json(['detail' => 'The local service connection is not configured. Complete the setup and try again.'], 503);
        }

        $conversationId = $prepared['conversationId'];
        $streamToken = $store->beginStream($conversationId);
        if ($streamToken === null) {
            return response()->json(['detail' => 'An answer is already being prepared for this chat. Wait for it to finish.'], 409);
        }
        $existing = $prepared['existing'];
        $messageText = $prepared['message'];
        $webOff = $prepared['webOff'];
        $allowWebSearch = $prepared['allowWebSearch'];
        $conversationTitle = $existing !== null
            ? $existing['title']
            : Str::limit(trim((string) preg_replace('/\s+/', ' ', $messageText)), ConversationStore::MAX_TITLE_LENGTH);

        try {
            $upstream = Http::accept('application/x-ndjson')->withToken($token)->withoutRedirecting()
                ->withOptions(['proxy' => '', 'stream' => true])->connectTimeout(3)->timeout($prepared['payload']['answer_mode'] === 'rag' ? 210 : 120)
                ->post('http://127.0.0.1:8001/api/v1/chat/stream', $prepared['payload']);
        } catch (ConnectionException) {
            $store->finishStream($conversationId, $streamToken, $messageText, null);

            return response()->json(['detail' => 'SANDIG cannot reach the local backend. Start the backend service and try again.'], 503);
        }

        if ($upstream->status() !== 200) {
            $store->finishStream($conversationId, $streamToken, $messageText, null);

            return response()->json(['detail' => 'SANDIG cannot answer right now. Check the knowledge status and local services, then try again.'], 503);
        }

        $body = $upstream->toPsrResponse()->getBody();
        $session = $request->session();

        return response()->stream(function () use ($body, $session, $conversationId, $streamToken, $conversationTitle, $messageText, $webOff, $allowWebSearch): void {
            $flushOutput = ! app()->runningUnitTests();
            if ($flushOutput && function_exists('ob_get_level')) {
                while (ob_get_level() > 0) {
                    ob_end_flush();
                }
            }

            $emit = static function (array $event) use ($flushOutput): void {
                echo json_encode($event, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES)."\n";
                if ($flushOutput) {
                    flush();
                }
            };

            $emit([
                'type' => 'conversation',
                'id' => $conversationId,
                'title' => $conversationTitle,
                'url' => route('chat.show', ['conversation' => $conversationId]),
                'delete_url' => route('chat.destroy', ['conversation' => $conversationId]),
            ]);

            $buffer = '';
            $meta = null;
            $accumulated = '';
            $finalAnswer = null;
            $completed = false;
            $errorDetail = 'The answer was interrupted and was not saved. Please try again.';

            $processLine = function (string $line) use (&$meta, &$accumulated, &$finalAnswer, &$completed, &$errorDetail, $allowWebSearch, $emit): void {
                if (trim($line) === '') {
                    return;
                }
                $decoded = json_decode(trim($line), true);
                if ($completed || ! is_array($decoded) || ! is_string($decoded['type'] ?? null)) {
                    throw new \RuntimeException('Invalid stream sequence.');
                }

                if ($decoded['type'] === 'error') {
                    if (is_string($decoded['detail'] ?? null) && trim($decoded['detail']) !== '') {
                        $errorDetail = Str::limit(trim($decoded['detail']), 400, '').' This response was not saved.';
                    }
                    throw new \RuntimeException('Upstream stream failed.');
                }
                if ($decoded['type'] === 'meta') {
                    $parsed = $this->parseMetaPayload($decoded, $allowWebSearch);
                    if ($parsed === null || $accumulated !== '') {
                        throw new \RuntimeException('Invalid stream metadata.');
                    }
                    $meta = $parsed;
                    $emit(['type' => 'meta', ...$parsed]);

                    return;
                }
                if ($meta === null) {
                    throw new \RuntimeException('Missing stream metadata.');
                }
                if ($decoded['type'] === 'token' && is_string($decoded['text'] ?? null)) {
                    $accumulated .= $decoded['text'];
                    if (strlen($accumulated) > 131072) {
                        throw new \RuntimeException('Stream answer exceeds its limit.');
                    }
                    $emit(['type' => 'token', 'text' => $decoded['text']]);

                    return;
                }
                if ($decoded['type'] === 'done' && is_string($decoded['answer'] ?? null)
                    && trim($decoded['answer']) !== '' && strlen($decoded['answer']) <= 131072) {
                    $finalAnswer = trim($decoded['answer']);
                    $completed = true;

                    return;
                }

                throw new \RuntimeException('Invalid stream event.');
            };

            try {
                while (! $body->eof()) {
                    $chunk = $body->read(1024);
                    if ($chunk === '') {
                        usleep(10000);

                        continue;
                    }
                    $buffer .= $chunk;
                    if (strlen($buffer) > 2097152) {
                        throw new \RuntimeException('Stream event exceeds its limit.');
                    }
                    while (($pos = strpos($buffer, "\n")) !== false) {
                        $line = substr($buffer, 0, $pos);
                        $buffer = substr($buffer, $pos + 1);
                        $processLine($line);
                    }
                }
                if (trim($buffer) !== '') {
                    $processLine($buffer);
                }
                if (! $completed || $meta === null || $finalAnswer === null) {
                    throw new \RuntimeException('Stream ended before completion.');
                }

                $saved = $this->finishStreamSession($session, $conversationId, $streamToken, $messageText, [
                    ...$meta,
                    'answer' => $finalAnswer,
                    'web_mode' => $webOff ? 'off' : 'auto',
                ]);
                if ($saved) {
                    $emit(['type' => 'done', 'answer' => $finalAnswer, 'conversation_id' => $conversationId]);
                } else {
                    $emit(['type' => 'error', 'detail' => 'This response was not saved. The chat may have been deleted or changed in another tab.']);
                }
            } catch (\Throwable) {
                $this->finishStreamSession($session, $conversationId, $streamToken, $messageText, null);
                $emit(['type' => 'error', 'detail' => $errorDetail]);
            } finally {
                $body->close();
            }
        }, 200, [
            'Content-Type' => 'application/x-ndjson',
            'Cache-Control' => 'no-store',
            'X-Accel-Buffering' => 'no',
        ]);
    }

    /**
     * Reload under the same lock used by session middleware before committing.
     *
     * @param  array<string, mixed>|null  $assistant
     */
    private function finishStreamSession(Session $session, string $conversationId, string $streamToken, string $question, ?array $assistant): bool
    {
        try {
            return Cache::store(app('session')->blockDriver())->lock('session:'.$session->getId(), 15)
                ->block(10, function () use ($session, $conversationId, $streamToken, $question, $assistant): bool {
                    $session->flush();
                    $session->start();
                    $saved = (new ConversationStore($session))->finishStream($conversationId, $streamToken, $question, $assistant);
                    $session->save();

                    return $saved;
                });
        } catch (\Throwable $exception) {
            report($exception);

            return false;
        }
    }

    public function destroy(Request $request, string $conversation): RedirectResponse
    {
        abort_unless($this->store($request)->delete($conversation), 404);

        return redirect()->route('chat.index', [], 303)->with(self::STATUS_FLASH, 'Chat deleted.');
    }

    public function destroyAll(Request $request): RedirectResponse
    {
        $this->store($request)->clear();

        return redirect()->route('chat.index', [], 303)->with(self::STATUS_FLASH, 'All chats deleted.');
    }

    public function updateSettings(Request $request): RedirectResponse
    {
        $store = $this->store($request);
        $validator = Validator::make($request->only(
            'response_detail', 'return_to', 'answer_mode', 'model', 'temperature', 'top_p', 'max_tokens', 'num_ctx', 'system_prompt',
        ), [
            'response_detail' => ['required', 'in:brief,standard,detailed'],
            'return_to' => ['nullable', 'uuid'],
            'answer_mode' => ['sometimes', 'required', 'in:rag,llm'],
            'model' => ['nullable', 'string', 'max:128'],
            'temperature' => ['nullable', 'numeric', 'min:0', 'max:1.5'],
            'top_p' => ['nullable', 'numeric', 'min:0.1', 'max:1'],
            'max_tokens' => ['nullable', 'integer', 'min:64', 'max:2048'],
            'num_ctx' => ['nullable', 'integer', 'min:1024', 'max:16384'],
            'system_prompt' => ['nullable', 'string', 'max:2000'],
        ]);

        if ($validator->fails()) {
            return redirect()->route('chat.index', [], 303)->with(self::STATUS_FLASH, 'Settings were not saved. Check your model parameters and try again.');
        }

        $input = $validator->validated();
        $overrides = [];
        foreach (['answer_mode', 'model', 'temperature', 'top_p', 'max_tokens', 'num_ctx', 'system_prompt'] as $key) {
            if ($request->has($key)) {
                $overrides[$key] = $input[$key] ?? null;
            }
        }

        $store->saveSettings(
            $input['response_detail'],
            $request->has('web_off') ? $request->input('web_off') === '1' : null,
            $overrides,
        );

        $returnTo = ! empty($input['return_to']) && $store->find($input['return_to']) !== null
            ? route('chat.show', ['conversation' => $input['return_to']])
            : route('chat.index');

        return redirect($returnTo, 303)->with(self::STATUS_FLASH, 'Model & chat settings saved.');
    }

    /**
     * @return array<string, mixed>
     */
    private function validateAndBuildUpstreamPayload(Request $request, ConversationStore $store): array
    {
        $validator = Validator::make($request->only(
            'message', 'language', 'response_detail', 'answer_mode', 'conversation_id', 'latitude', 'longitude', 'accuracy',
        ), [
            'message' => ['required', 'string', 'max:4000'],
            'language' => ['nullable', 'in:auto,en,fil'],
            'response_detail' => ['nullable', 'in:brief,standard,detailed'],
            'answer_mode' => ['sometimes', 'required', 'string', 'in:rag,llm'],
            'conversation_id' => ['nullable', 'uuid'],
            'latitude' => ['nullable', 'numeric', 'min:-90', 'max:90'],
            'longitude' => ['nullable', 'numeric', 'min:-180', 'max:180'],
            'accuracy' => ['nullable', 'numeric', 'min:0', 'max:100000'],
        ]);

        if ($validator->fails()) {
            if ($validator->errors()->has('answer_mode')) {
                return ['error' => 'Choose RAG or LLM, then try again.'];
            }

            return ['error' => 'Enter a question of up to 4,000 characters, then try again.'];
        }

        $input = $validator->validated();
        $existing = null;
        if (! empty($input['conversation_id'])) {
            $existing = $store->find($input['conversation_id']);
            abort_if($existing === null, 404);
        }

        $webPreference = match ($request->input('web_off')) {
            '1' => true,
            '0' => false,
            default => null,
        };
        $store->saveSettings(
            $input['response_detail'] ?? null,
            $webPreference,
            isset($input['answer_mode']) ? ['answer_mode' => $input['answer_mode']] : [],
        );
        $settings = $store->settings();
        $llm = $settings['answer_mode'] === 'llm';
        $webOff = $settings['web_off'];
        $allowWebSearch = ! $webOff;
        $conversationId = $existing['id'] ?? (string) Str::uuid();

        $payload = [
            'message' => $input['message'],
            'language' => $input['language'] ?? 'auto',
            'response_detail' => $input['response_detail'] ?? $settings['detail'],
            'conversation_id' => $conversationId,
            'answer_mode' => $settings['answer_mode'],
            'allow_web_search' => $allowWebSearch,
            'auto_web_search' => $allowWebSearch,
        ];

        if (in_array($settings['answer_mode'], ['rag', 'llm'], true)) {
            $payload += [
                'temperature' => $settings['temperature'],
                'top_p' => $settings['top_p'],
                'max_tokens' => $settings['max_tokens'],
                'num_ctx' => $settings['num_ctx'],
            ];

            if ($llm) {
                $payload['history'] = $existing !== null ? $store->historyForApi($existing['id']) : [];
            }
            if ($settings['model'] !== null) {
                $payload['model'] = $settings['model'];
            }
            if ($settings['system_prompt'] !== '') {
                $payload['system_prompt'] = $settings['system_prompt'];
            }
            if ($llm && isset($input['latitude'], $input['longitude'])) {
                $payload['location'] = [
                    'latitude' => (float) $input['latitude'],
                    'longitude' => (float) $input['longitude'],
                    'accuracy' => isset($input['accuracy']) ? (float) $input['accuracy'] : null,
                ];
            }
        }

        return [
            'message' => $input['message'],
            'existing' => $existing,
            'conversationId' => $conversationId,
            'webOff' => $webOff,
            'allowWebSearch' => $allowWebSearch,
            'payload' => $payload,
        ];
    }

    /**
     * @return array{default_model: string, models: list<array{name: string, size: int}>}
     */
    private function fetchAvailableModels(): array
    {
        $defaultModel = (string) config('services.sandig.default_model', 'qwen2.5:3b');
        $fallback = ['default_model' => $defaultModel, 'models' => [['name' => $defaultModel, 'size' => 0]]];
        $token = config('services.sandig.token');
        if (! is_string($token) || $token === '') {
            return $fallback;
        }

        try {
            $response = Http::acceptJson()->withToken($token)->withoutRedirecting()
                ->withOptions(['proxy' => ''])->connectTimeout(1)->timeout(2)
                ->get('http://127.0.0.1:8001/api/v1/models');
            if ($response->status() !== 200) {
                return $fallback;
            }
            $data = $response->json();
            if (! is_array($data) || ! is_string($data['default_model'] ?? null) || ! is_array($data['models'] ?? null)) {
                return $fallback;
            }
            $models = [];
            foreach ($data['models'] as $entry) {
                if (is_array($entry) && is_string($entry['name'] ?? null) && $entry['name'] !== '') {
                    $models[] = [
                        'name' => $entry['name'],
                        'size' => is_int($entry['size'] ?? null) ? $entry['size'] : 0,
                    ];
                }
            }

            return $models !== [] ? ['default_model' => $data['default_model'], 'models' => $models] : $fallback;
        } catch (ConnectionException) {
            return $fallback;
        }
    }

    /**
     * @return array<string, mixed>
     */
    private function fetchKnowledgeStatus(): array
    {
        $unavailable = [
            'status' => 'unavailable', 'ready' => false,
            'message' => 'Knowledge status is unavailable. Start the local backend, then refresh this page.',
            'document_count' => 0, 'indexed_documents' => 0, 'chunk_count' => 0,
            'historical' => false, 'confidential' => false,
        ];
        $token = config('services.sandig.token');
        if (! is_string($token) || $token === '') {
            return [...$unavailable, 'message' => 'Complete the local service setup before using Document RAG.'];
        }

        try {
            $response = Http::acceptJson()->withToken($token)->withoutRedirecting()
                ->withOptions(['proxy' => ''])->connectTimeout(1)->timeout(5)
                ->get('http://127.0.0.1:8001/api/v1/knowledge/status');
            $data = $response->json();
            if ($response->status() !== 200 || ! is_array($data)
                || ! is_bool($data['ready'] ?? null) || ! is_string($data['message'] ?? null)
                || ! is_string($data['status'] ?? null)) {
                return $unavailable;
            }
            foreach (['document_count', 'indexed_documents', 'chunk_count'] as $key) {
                if (! is_int($data[$key] ?? null) || $data[$key] < 0) {
                    return $unavailable;
                }
            }
            if (! in_array($data['status'], ['ready', 'manifest_missing', 'manifest_invalid', 'index_missing', 'index_stale', 'embedding_unavailable', 'model_unavailable', 'unavailable'], true)
                || $data['ready'] !== ($data['status'] === 'ready')) {
                return $unavailable;
            }

            return [
                'status' => $data['status'], 'ready' => $data['ready'],
                'message' => Str::limit($data['message'], 400, ''),
                'document_count' => $data['document_count'], 'indexed_documents' => $data['indexed_documents'],
                'chunk_count' => $data['chunk_count'],
                'historical' => ($data['historical'] ?? false) === true,
                'confidential' => ($data['confidential'] ?? false) === true,
            ];
        } catch (ConnectionException) {
            return $unavailable;
        }
    }

    private function store(Request $request): ConversationStore
    {
        return new ConversationStore($request->session());
    }

    /**
     * @param  array{id: string, title: string, created_at: int, updated_at: int, messages: list<array<string, mixed>>}|null  $conversation
     * @param  array<string, mixed>  $extra
     */
    private function render(Request $request, ?array $conversation, array $extra = [], int $status = 200): Response
    {
        $store = $this->store($request);
        $latest = $request->session()->get(self::LATEST_FLASH);
        $settings = $store->settings();
        $model = $settings['model'] ?? (string) config('services.sandig.default_model', 'qwen2.5:3b');
        $modelInfo = $status === 200
            ? $this->fetchAvailableModels()
            : ['default_model' => $model, 'models' => [['name' => $model, 'size' => 0]]];

        return response()->view('chat', [
            'conversations' => array_map(fn (array $c): array => [
                'id' => $c['id'],
                'title' => $c['title'],
                'updated_at' => $c['updated_at'],
            ], $store->all()),
            'conversation' => $conversation,
            'settings' => $settings,
            'availableModels' => $modelInfo['models'],
            'knowledgeStatus' => $status === 200 && $settings['answer_mode'] === 'rag' ? $this->fetchKnowledgeStatus() : null,
            'activeModel' => $settings['model'] ?? $modelInfo['default_model'],
            'highlightLatest' => $conversation !== null && is_string($latest) && hash_equals($conversation['id'], $latest),
            'statusMessage' => $request->session()->get(self::STATUS_FLASH),
            'limits' => [
                'conversations' => ConversationStore::MAX_CONVERSATIONS,
                'messages' => ConversationStore::MAX_MESSAGES,
                'hours' => intdiv(ConversationStore::MAX_AGE_SECONDS, 3600),
            ],
            ...$extra,
        ], $status)->header('Cache-Control', 'no-store');
    }

    /**
     * @return array{
     *     response_type: string,
     *     evidence_status: string,
     *     citations: list<array<string, mixed>>,
     *     web_search_used: bool,
     *     language: ?string,
     *     checked_at: ?string,
     *     model: ?string,
     * }|null
     */
    private function parseMetaPayload(mixed $payload, bool $allowWebSearch): ?array
    {
        if (! is_array($payload)) {
            return null;
        }

        $responseType = $payload['response_type'] ?? null;
        $evidenceStatus = $payload['evidence_status'] ?? null;
        $rawCitations = $payload['citations'] ?? null;
        $webSearchUsed = $payload['web_search_used'] ?? null;
        $language = $payload['language'] ?? null;
        $checkedAt = $payload['checked_at'] ?? null;
        $model = $payload['model'] ?? null;

        if (! is_string($responseType) || ! in_array($responseType, self::RESPONSE_TYPES, true)) {
            return null;
        }

        if (! is_string($evidenceStatus) || ! in_array($evidenceStatus, self::EVIDENCE_STATUSES, true)) {
            return null;
        }

        if (($evidenceStatus === 'emergency') !== ($responseType === 'emergency')) {
            return null;
        }

        if (! is_bool($webSearchUsed)) {
            return null;
        }

        if ($language !== null && ! in_array($language, ['en', 'fil'], true)) {
            return null;
        }

        if ($webSearchUsed && (! $allowWebSearch || in_array($evidenceStatus, ['emergency', 'out_of_scope'], true))) {
            return null;
        }

        if ($checkedAt !== null && ! is_string($checkedAt)) {
            return null;
        }

        if ($model !== null && ! is_string($model)) {
            return null;
        }

        if (! is_array($rawCitations) || ! array_is_list($rawCitations) || count($rawCitations) > KnowledgeEvidence::MAX_CITATIONS) {
            return null;
        }

        $citations = [];
        foreach ($rawCitations as $rawCitation) {
            $normalized = $this->normalizeCitation($rawCitation, $webSearchUsed);
            if ($normalized === null) {
                return null;
            }
            $citations[] = $normalized;
        }

        $evidence = KnowledgeEvidence::normalize($payload, $citations);
        if ($evidence === null) {
            return null;
        }
        if ($citations === [] && ($evidenceStatus === 'supported'
            || ($evidenceStatus === 'partially_supported' && $evidence['maps'] === []))) {
            return null;
        }

        $normalized = [
            'response_type' => $responseType,
            'evidence_status' => $evidenceStatus,
            'citations' => $citations,
            'web_search_used' => $webSearchUsed,
            'language' => $language,
            'checked_at' => is_string($checkedAt) && trim($checkedAt) !== '' ? $checkedAt : null,
            'model' => is_string($model) && trim($model) !== '' ? trim($model) : null,
            ...$evidence,
        ];
        $encoded = json_encode($normalized, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);

        return is_string($encoded) && strlen($encoded) <= KnowledgeEvidence::MAX_META_BYTES ? $normalized : null;
    }

    /**
     * @return array{
     *     answer: string,
     *     response_type: string,
     *     evidence_status: string,
     *     citations: list<array<string, mixed>>,
     *     web_search_used: bool,
     *     language: ?string,
     *     checked_at: ?string,
     *     model: ?string,
     * }|null
     */
    private function parseChatPayload(mixed $payload, bool $allowWebSearch): ?array
    {
        if (! is_array($payload)) {
            return null;
        }

        $answer = $payload['answer'] ?? null;
        if (! is_string($answer) || trim($answer) === '') {
            return null;
        }

        $meta = $this->parseMetaPayload($payload, $allowWebSearch);
        if ($meta === null) {
            return null;
        }

        return ['answer' => $answer, ...$meta];
    }

    /**
     * @return array{
     *     kind: string,
     *     source_id: ?string,
     *     is_curated_emergency_reference: bool,
     *     version: ?string,
     *     title: string,
     *     publisher: string,
     *     url: ?string,
     *     page: ?int,
     *     section: ?string,
     *     publication_date: ?string,
     *     observed_at: ?string,
     *     passage: ?string,
     * }|null
     */
    private function normalizeCitation(mixed $item, bool $webSearchUsed): ?array
    {
        if (! is_array($item)) {
            return null;
        }

        $kind = $item['kind'] ?? null;
        if (! is_string($kind) || ! in_array($kind, self::CITATION_KINDS, true)) {
            return null;
        }

        if ($kind === 'web_search' && ! $webSearchUsed) {
            return null;
        }

        $title = $item['title'] ?? null;
        $publisher = $item['publisher'] ?? null;
        if (! is_string($title) || trim($title) === '' || ! is_string($publisher) || trim($publisher) === '') {
            return null;
        }

        $optionalStrings = ['source_id', 'version', 'section', 'publication_date', 'observed_at', 'passage', 'source_note'];
        $optionalValues = [];
        foreach ($optionalStrings as $field) {
            $value = $item[$field] ?? null;
            if ($value !== null && ! is_string($value)) {
                return null;
            }
            $optionalValues[$field] = is_string($value) && trim($value) !== '' ? $value : null;
        }

        $page = $item['page'] ?? null;
        if ($page !== null && (! is_int($page) || $page < 1)) {
            return null;
        }

        $rawUrl = $item['url'] ?? null;
        if ($rawUrl !== null && ! is_string($rawUrl)) {
            return null;
        }
        if (isset($item['verification_status']) && ! in_array($item['verification_status'], ['approved', 'local', 'unverified'], true)) {
            return null;
        }
        if (isset($item['source_type']) && ! in_array($item['source_type'], ['document', 'worksheet'], true)) {
            return null;
        }

        return [
            'kind' => $kind,
            'source_id' => $optionalValues['source_id'],
            'is_curated_emergency_reference' => $kind === 'indexed_document' && $optionalValues['source_id'] === null,
            'version' => $optionalValues['version'],
            'title' => $title,
            'publisher' => $publisher,
            'url' => $this->sanitizeHttpsUrl($rawUrl),
            'page' => $page,
            'section' => $optionalValues['section'],
            'publication_date' => $optionalValues['publication_date'],
            'observed_at' => $optionalValues['observed_at'],
            'passage' => $optionalValues['passage'],
            'source_note' => $optionalValues['source_note'],
            'historical' => ($item['historical'] ?? false) === true,
            'confidential' => ($item['confidential'] ?? false) === true,
            'source_type' => ($item['source_type'] ?? null) === 'worksheet' ? 'worksheet' : 'document',
            'verification_status' => in_array($item['verification_status'] ?? null, ['local', 'unverified'], true) ? $item['verification_status'] : 'approved',
        ];
    }

    private function sanitizeHttpsUrl(?string $url): ?string
    {
        if ($url === null) {
            return null;
        }

        $url = trim($url);
        if ($url === '' || preg_match('/[\x00-\x1F\x7F\s]/', $url) === 1) {
            return null;
        }

        if (filter_var($url, FILTER_VALIDATE_URL) === false) {
            return null;
        }

        $parts = parse_url($url);
        if (! is_array($parts)) {
            return null;
        }

        if (strtolower((string) ($parts['scheme'] ?? '')) !== 'https') {
            return null;
        }

        $host = $parts['host'] ?? null;
        if (! is_string($host) || $host === '') {
            return null;
        }

        return $url;
    }
}
