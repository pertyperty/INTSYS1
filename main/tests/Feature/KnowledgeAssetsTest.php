<?php

use Illuminate\Http\Client\Request;
use Illuminate\Support\Facades\Http;

beforeEach(function () {
    config(['services.sandig.token' => 'private-asset-test-token']);
    Http::preventStrayRequests();
});

test('local PDF and workbook links proxy authenticated bytes without exposing backend headers', function (string $mime, string $extension, string $disposition) {
    $bytes = 'Synthetic private file bytes';
    Http::fake(['127.0.0.1:8001/api/v1/knowledge/documents/test-source' => Http::response($bytes, 200, [
        'Content-Type' => $mime, 'Content-Length' => strlen($bytes),
        'Content-Disposition' => 'attachment; filename="private-disk-path"', 'X-Private-Path' => '/private/secret',
    ])]);

    $response = $this->get('/knowledge/documents/test-source?url=https://example.invalid/');

    $response->assertOk()->assertHeader('Content-Type', $mime)->assertHeader('Cache-Control', 'no-store, private')
        ->assertHeader('X-Content-Type-Options', 'nosniff')
        ->assertHeader('Content-Disposition', $disposition.'; filename="test-source.'.$extension.'"')
        ->assertHeaderMissing('X-Private-Path')->assertHeaderMissing('Set-Cookie');
    expect($response->streamedContent())->toBe($bytes);
    Http::assertSent(fn (Request $request): bool => $request->method() === 'GET'
        && $request->url() === 'http://127.0.0.1:8001/api/v1/knowledge/documents/test-source'
        && $request->hasHeader('Authorization', 'Bearer private-asset-test-token'));
})->with([
    'PDF' => ['application/pdf', 'pdf', 'inline'],
    'workbook' => ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'xlsx', 'attachment'],
]);

test('reference maps use fixed IDs and validated image types', function () {
    Http::fake(['127.0.0.1:8001/api/v1/knowledge/maps/landslide' => Http::response('synthetic image', 200, ['Content-Type' => 'image/webp'])]);

    $response = $this->get('/knowledge/maps/landslide');
    $response->assertOk()->assertHeader('Content-Type', 'image/webp')->assertHeader('Cache-Control', 'no-store, private');
    expect($response->streamedContent())->toBe('synthetic image');
    Http::assertSent(fn (Request $request): bool => $request->url() === 'http://127.0.0.1:8001/api/v1/knowledge/maps/landslide'
        && $request->hasHeader('Authorization', 'Bearer private-asset-test-token'));
});

test('PDF byte ranges are forwarded only when valid and preserve partial response metadata', function () {
    Http::fake(['127.0.0.1:8001/api/v1/knowledge/documents/test-source' => Http::response('PDF', 206, [
        'Content-Type' => 'application/pdf', 'Content-Length' => '3', 'Content-Range' => 'bytes 0-2/100', 'Accept-Ranges' => 'bytes',
    ])]);

    $response = $this->get('/knowledge/documents/test-source', ['Range' => 'bytes=0-2']);
    $response->assertStatus(206)->assertHeader('Content-Range', 'bytes 0-2/100')->assertHeader('Accept-Ranges', 'bytes');
    expect($response->streamedContent())->toBe('PDF');
    Http::assertSent(fn (Request $request): bool => $request->hasHeader('Range', 'bytes=0-2'));
});

test('invalid local asset identifiers are rejected before contacting the backend', function (string $path) {
    Http::fake();

    $this->get($path)->assertNotFound();

    Http::assertNothingSent();
})->with(['/knowledge/maps/arbitrary-map', '/knowledge/documents/UPPERCASE', '/knowledge/documents/source.pdf', '/knowledge/documents/a%2Fb', '/knowledge/documents/'.str_repeat('a', 65)]);

test('private asset requests from non-loopback clients are denied', function () {
    Http::fake();

    $this->withServerVariables(['REMOTE_ADDR' => '192.0.2.15'])->get('/knowledge/maps/landslide')->assertForbidden();

    Http::assertNothingSent();
});

test('invalid range requests never reach the backend', function (string $range) {
    Http::fake();

    $this->get('/knowledge/documents/test-source', ['Range' => $range])->assertStatus(416);

    Http::assertNothingSent();
})->with(['items=1-2', 'bytes=0-1,4-5', 'bytes=invalid', 'bytes=-']);

test('asset failures do not forward unsafe content redirects or private backend details', function (int $status, array $headers) {
    Http::fake(['127.0.0.1:8001/api/v1/knowledge/documents/test-source' => Http::response('private backend detail', $status, $headers)]);

    $this->get('/knowledge/documents/test-source')->assertServiceUnavailable()
        ->assertDontSee('private backend detail')->assertDontSee('private-asset-test-token')->assertHeaderMissing('Location');
})->with([
    'HTML instead of a file' => [200, ['Content-Type' => 'text/html']],
    'redirect' => [302, ['Location' => 'https://example.invalid/private.pdf', 'Content-Type' => 'application/pdf']],
    'upstream error' => [500, ['Content-Type' => 'application/pdf']],
    'oversized file' => [200, ['Content-Type' => 'application/pdf', 'Content-Length' => '134217729']],
    'unsolicited range' => [206, ['Content-Type' => 'application/pdf', 'Content-Range' => 'bytes 0-2/100']],
]);

test('missing asset credentials and connection failures return a local availability message', function () {
    Http::fake(['*' => Http::failedConnection()]);
    $this->get('/knowledge/maps/landslide')->assertServiceUnavailable()->assertSee('local source file is unavailable');

    config(['services.sandig.token' => '']);
    $this->get('/knowledge/documents/test-source')->assertServiceUnavailable()->assertDontSee('private-asset-test-token');
    Http::assertSentCount(1);
});
