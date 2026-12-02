<?php

namespace App\Http\Controllers;

use App\Services\KnowledgeEvidence;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\Http;
use Symfony\Component\HttpFoundation\StreamedResponse;

class KnowledgeAssetController extends Controller
{
    private const int MAX_ASSET_BYTES = 134217728;

    public function document(Request $request, string $source): Response|StreamedResponse
    {
        abort_unless(KnowledgeEvidence::validSourceId($source), 404);

        return $this->proxy($request, 'documents/'.$source, $source, [
            'application/pdf' => 'pdf',
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' => 'xlsx',
        ]);
    }

    public function map(Request $request, string $map): Response|StreamedResponse
    {
        abort_unless(in_array($map, KnowledgeEvidence::MAP_IDS, true), 404);

        return $this->proxy($request, 'maps/'.$map, $map, [
            'image/webp' => 'webp', 'image/png' => 'png', 'image/jpeg' => 'jpg',
        ]);
    }

    /**
     * @param  array<string, string>  $types
     */
    private function proxy(Request $request, string $path, string $name, array $types): Response|StreamedResponse
    {
        abort_unless(in_array($request->ip(), ['127.0.0.1', '::1'], true), 403, 'Private source files are available on the local computer only.');
        $token = config('services.sandig.token');
        if (! is_string($token) || $token === '') {
            return $this->unavailable();
        }
        $range = $request->header('Range');
        if ($range !== null && (strlen($range) > 80 || preg_match('/\Abytes=(?:[0-9]+-[0-9]*|-[0-9]+)\z/', $range) !== 1)) {
            return response('Invalid byte range.', 416)->header('Cache-Control', 'private, no-store');
        }

        try {
            $pending = Http::withToken($token)->withoutRedirecting()->withOptions(['proxy' => '', 'stream' => true])
                ->connectTimeout(3)->timeout(90)->accept(implode(', ', array_keys($types)));
            if ($range !== null) {
                $pending = $pending->withHeaders(['Range' => $range]);
            }
            $upstream = $pending->get('http://127.0.0.1:8001/api/v1/knowledge/'.$path);
        } catch (ConnectionException) {
            return $this->unavailable();
        }

        if (in_array($upstream->status(), [404, 416], true)) {
            $upstream->toPsrResponse()->getBody()->close();

            return response($upstream->status() === 404 ? 'Local source file not found.' : 'The requested byte range is unavailable.', $upstream->status())
                ->header('Cache-Control', 'private, no-store');
        }
        $type = strtolower(trim(explode(';', $upstream->header('Content-Type'))[0]));
        $length = $upstream->header('Content-Length');
        if (! in_array($upstream->status(), [200, 206], true) || ! isset($types[$type])
            || ($length !== '' && (! ctype_digit($length) || (int) $length > self::MAX_ASSET_BYTES))) {
            $upstream->toPsrResponse()->getBody()->close();

            return $this->unavailable();
        }
        $headers = [
            'Content-Type' => $type,
            'Content-Disposition' => ($type === 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' ? 'attachment' : 'inline').'; filename="'.$name.'.'.$types[$type].'"',
            'Cache-Control' => 'private, no-store',
            'X-Content-Type-Options' => 'nosniff',
        ];
        if ($length !== '') {
            $headers['Content-Length'] = $length;
        }
        if ($upstream->status() === 206) {
            $contentRange = $upstream->header('Content-Range');
            if ($range === null || preg_match('/\Abytes [0-9]+-[0-9]+\/[0-9]+\z/', $contentRange) !== 1) {
                $upstream->toPsrResponse()->getBody()->close();

                return $this->unavailable();
            }
            $headers['Content-Range'] = $contentRange;
        }
        if ($upstream->header('Accept-Ranges') === 'bytes') {
            $headers['Accept-Ranges'] = 'bytes';
        }
        $body = $upstream->toPsrResponse()->getBody();

        return response()->stream(function () use ($body): void {
            $bytes = 0;
            try {
                while (! $body->eof()) {
                    $chunk = $body->read(65536);
                    $bytes += strlen($chunk);
                    if ($bytes > self::MAX_ASSET_BYTES) {
                        throw new \RuntimeException('Local source file exceeded its permitted size.');
                    }
                    echo $chunk;
                    if (! app()->runningUnitTests()) {
                        flush();
                    }
                }
            } finally {
                $body->close();
            }
        }, $upstream->status(), $headers);
    }

    private function unavailable(): Response
    {
        return response('The local source file is unavailable. Check the backend and private knowledge pack, then try again.', 503)
            ->header('Cache-Control', 'private, no-store');
    }
}
