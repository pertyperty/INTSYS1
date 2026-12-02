<?php

namespace App\Services;

use Illuminate\Support\Str;

class KnowledgeEvidence
{
    public const array MAP_IDS = ['landslide', 'seismic', 'sinkhole', 'forest-fire', 'physical-environmental', 'fault-lines'];

    public const int MAX_CITATIONS = 160;

    public const int MAX_QUOTES = 4;

    public const int MAX_WORKSHEET_RESULTS = 129;

    public const int MAX_META_BYTES = 1048576;

    public static function validSourceId(mixed $value): bool
    {
        return is_string($value) && preg_match('/\A[a-z0-9][a-z0-9-]{0,63}\z/', $value) === 1;
    }

    /**
     * @param  array<string, mixed>  $citation
     */
    public static function documentUrl(array $citation): ?string
    {
        if (($citation['kind'] ?? null) !== 'indexed_document' || ! self::validSourceId($citation['source_id'] ?? null)) {
            return null;
        }
        if (($citation['source_type'] ?? null) === 'worksheet') {
            return route('knowledge.document', ['source' => $citation['source_id']], false);
        }
        if (! is_int($citation['page'] ?? null) || $citation['page'] < 1) {
            return null;
        }

        return route('knowledge.document', ['source' => $citation['source_id']], false).'#page='.$citation['page'];
    }

    /**
     * @param  array<string, mixed>  $payload
     * @param  list<array<string, mixed>>  $citations
     * @return array{source_quotes: list<array<string, mixed>>, maps: list<array<string, string>>, worksheet_results: list<array<string, mixed>>}|null
     */
    public static function normalize(array $payload, array $citations): ?array
    {
        $quotes = $payload['source_quotes'] ?? [];
        $maps = $payload['maps'] ?? [];
        $rows = $payload['worksheet_results'] ?? [];
        foreach ([[$quotes, self::MAX_QUOTES], [$maps, count(self::MAP_IDS)], [$rows, self::MAX_WORKSHEET_RESULTS]] as [$items, $limit]) {
            if (! is_array($items) || ! array_is_list($items) || count($items) > $limit) {
                return null;
            }
        }

        $normalized = ['source_quotes' => [], 'maps' => [], 'worksheet_results' => []];
        foreach ($quotes as $quote) {
            if (! is_array($quote) || ! self::citationNumber($quote['citation'] ?? null, $citations)
                || ! self::text($quote['text'] ?? null, 1200) || ! self::text($quote['search_text'] ?? null, 240)) {
                return null;
            }
            $citation = $citations[$quote['citation'] - 1];
            $text = preg_replace('/\s+/u', ' ', trim($quote['text']));
            $search = preg_replace('/\s+/u', ' ', trim($quote['search_text']));
            if ($citation['kind'] !== 'indexed_document' || $text === null || $search === null || ! str_contains($text, $search)) {
                return null;
            }
            $normalized['source_quotes'][] = ['citation' => $quote['citation'], 'text' => $quote['text'], 'search_text' => $quote['search_text']];
        }

        $seenMaps = [];
        foreach ($maps as $map) {
            if (! is_array($map) || ! is_string($map['id'] ?? null) || ! in_array($map['id'], self::MAP_IDS, true)
                || isset($seenMaps[$map['id']]) || ! self::text($map['title'] ?? null, 160)
                || ! self::text($map['alt'] ?? null, 500) || ! self::text($map['note'] ?? null, 1000, true)) {
                return null;
            }
            $seenMaps[$map['id']] = true;
            $normalized['maps'][] = ['id' => $map['id'], 'title' => $map['title'], 'alt' => $map['alt'], 'note' => $map['note']];
        }

        foreach ($rows as $row) {
            if (! is_array($row) || ! self::citationNumber($row['citation'] ?? null, $citations)
                || ! self::validSourceId($row['source_id'] ?? null) || ! is_int($row['row'] ?? null)
                || $row['row'] < 1 || $row['row'] > 10000 || ! self::text($row['barangay'] ?? null, 120)
                || ! self::text($row['hazard'] ?? null, 100) || ! self::text($row['value'] ?? null, 1000)
                || ! self::text($row['note'] ?? null, 1500, true)) {
                return null;
            }
            $citation = $citations[$row['citation'] - 1];
            if ($citation['kind'] !== 'indexed_document' || ($citation['source_type'] ?? null) !== 'worksheet'
                || ($citation['source_id'] ?? null) !== $row['source_id'] || ($citation['page'] ?? null) !== null) {
                return null;
            }
            $normalized['worksheet_results'][] = array_intersect_key($row, array_flip(['barangay', 'row', 'hazard', 'value', 'note', 'source_id', 'citation']));
        }

        return $normalized;
    }

    /**
     * @param  list<array<string, mixed>>  $citations
     */
    private static function citationNumber(mixed $value, array $citations): bool
    {
        return is_int($value) && $value >= 1 && $value <= count($citations);
    }

    private static function text(mixed $value, int $limit, bool $allowEmpty = false): bool
    {
        return is_string($value) && ($allowEmpty || trim($value) !== '') && Str::length($value) <= $limit
            && ! str_contains($value, "\0");
    }
}
