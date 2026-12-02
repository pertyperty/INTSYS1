<?php

use App\Http\Controllers\ChatController;
use App\Http\Controllers\KnowledgeAssetController;
use App\Http\Controllers\SourceCatalogController;
use Illuminate\Foundation\Http\Middleware\PreventRequestForgery;
use Illuminate\Session\Middleware\StartSession;
use Illuminate\Support\Facades\Route;
use Illuminate\View\Middleware\ShareErrorsFromSession;

Route::get('/', [ChatController::class, 'index'])->block(15, 10)->name('chat.index');
Route::post('/chat', [ChatController::class, 'submit'])->block(240, 10)->middleware('throttle:20,1,chat:')->name('chat.submit');
Route::post('/chat/stream', [ChatController::class, 'stream'])->block(240, 10)->middleware('throttle:20,1,chat:')->name('chat.stream');
Route::get('/chats/{conversation}', [ChatController::class, 'show'])->block(15, 10)->whereUuid('conversation')->name('chat.show');
Route::delete('/chats/{conversation}', [ChatController::class, 'destroy'])->block(15, 10)->whereUuid('conversation')
    ->middleware('throttle:30,1,chat-delete:')->name('chat.destroy');
Route::delete('/chats', [ChatController::class, 'destroyAll'])->block(15, 10)->middleware('throttle:30,1,chat-delete:')->name('chat.destroyAll');
Route::post('/settings', [ChatController::class, 'updateSettings'])->block(15, 10)->middleware('throttle:30,1,settings:')->name('chat.settings');
Route::get('/sources', SourceCatalogController::class)->block(15, 10)->middleware('throttle:30,1,sources:')->name('sources.index');
Route::get('/knowledge/documents/{source}', [KnowledgeAssetController::class, 'document'])
    ->where('source', '[a-z0-9][a-z0-9-]{0,63}')
    ->withoutMiddleware([StartSession::class, ShareErrorsFromSession::class, PreventRequestForgery::class])
    ->middleware('throttle:120,1,knowledge-assets:')->name('knowledge.document');
Route::get('/knowledge/maps/{map}', [KnowledgeAssetController::class, 'map'])
    ->where('map', '[a-z][a-z-]{0,40}')
    ->withoutMiddleware([StartSession::class, ShareErrorsFromSession::class, PreventRequestForgery::class])
    ->middleware('throttle:120,1,knowledge-assets:')->name('knowledge.map');
