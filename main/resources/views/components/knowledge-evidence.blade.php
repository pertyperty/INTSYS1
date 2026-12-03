@props(['message', 'prefix'])
@php
    $citations = $message['citations'] ?? [];
    $quotes = $message['source_quotes'] ?? [];
    $rows = $message['worksheet_results'] ?? [];
    $maps = $message['maps'] ?? [];

    $riskBadgeClass = static function (string $value): string {
        $lower = strtolower(trim(explode('(', $value, 2)[0]));
        if (str_contains($lower, 'not classified') || str_contains($lower, 'not assessed') || str_contains($lower, 'needs validation')) {
            return 'risk-badge risk-badge-neutral';
        }
        if (str_contains($lower, 'very high')) {
            return 'risk-badge risk-badge-very-high';
        }
        if (str_contains($lower, 'moderate') && str_contains($lower, 'high')) {
            return 'risk-badge risk-badge-moderate-high';
        }
        if (str_contains($lower, 'high')) {
            return 'risk-badge risk-badge-high';
        }
        if (str_contains($lower, 'moderate') || str_contains($lower, 'medium')) {
            return 'risk-badge risk-badge-moderate';
        }
        if (str_contains($lower, 'very low')) {
            return 'risk-badge risk-badge-very-low';
        }
        if (str_contains($lower, 'low')) {
            return 'risk-badge risk-badge-low';
        }

        return 'risk-badge risk-badge-neutral';
    };
@endphp

@if ($quotes !== [])
    <details class="group/quotes mt-4 rounded-xl border border-teal-200 bg-teal-50/30">
        <summary class="flex cursor-pointer list-none items-center justify-between gap-2 rounded-xl px-3.5 py-2.5 text-xs font-semibold text-teal-900 hover:bg-teal-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-700 [&::-webkit-details-marker]:hidden">
            <span>Exact source quotes ({{ count($quotes) }})</span>
            <x-icon name="chevron-down" class="h-4 w-4 text-teal-700 transition group-open/quotes:rotate-180" />
        </summary>
        <section aria-label="Exact source quotes" class="space-y-3 border-t border-teal-200/70 p-3.5">
            <p class="text-xs leading-relaxed text-slate-600">Open the cited PDF page or worksheet, then use Ctrl+F or Cmd+F with the search phrase. PDF text layout can affect search matches.</p>
            @foreach ($quotes as $quoteIndex => $quote)
                @php
                    $citation = $citations[$quote['citation'] - 1];
                    $fileUrl = \App\Services\KnowledgeEvidence::documentUrl($citation);
                @endphp
                <div class="rounded-xl border border-teal-200 bg-white p-3.5">
                    <p class="text-xs font-medium text-slate-700">
                        <a data-citation-link href="#{{ $prefix }}-citation-{{ $quote['citation'] }}" class="font-semibold text-teal-800 underline decoration-teal-800/30 underline-offset-2 hover:text-teal-950">
                            [{{ $quote['citation'] }}] {{ $citation['title'] }}@if ($citation['page'] !== null) · PDF page {{ $citation['page'] }}@elseif ($citation['section'] !== null) · {{ $citation['section'] }}@endif
                        </a>
                    </p>
                    <div id="{{ $prefix }}-quote-{{ $quoteIndex }}" data-copy-raw="{{ $quote['text'] }}" class="sandig-prose mt-2 break-words border-l-2 border-teal-500 pl-3 text-sm leading-relaxed text-slate-900">{!! \App\Support\SafeMarkdown::toHtml($quote['text']) !!}</div>
                    <p class="mt-3 text-xs text-slate-600">Search phrase: <code id="{{ $prefix }}-search-{{ $quoteIndex }}" class="break-words font-mono text-slate-800">{{ $quote['search_text'] }}</code></p>
                    <div class="mt-3 flex flex-wrap items-center gap-2 text-xs">
                        <button type="button" data-copy-target="{{ $prefix }}-quote-{{ $quoteIndex }}" class="btn btn-secondary px-2.5 py-1.5 text-xs"><span data-copy-label aria-live="polite">Copy quote</span></button>
                        <button type="button" data-copy-target="{{ $prefix }}-search-{{ $quoteIndex }}" class="btn btn-secondary px-2.5 py-1.5 text-xs"><span data-copy-label aria-live="polite">Copy search phrase</span></button>
                        @if ($fileUrl !== null)
                            <a href="{{ $fileUrl }}" target="_blank" rel="noopener noreferrer" class="font-semibold text-teal-800 underline decoration-teal-800/30 underline-offset-2 hover:text-teal-950">{{ $citation['source_type'] === 'worksheet' ? 'Download XLSX' : 'Open PDF at page '.$citation['page'] }}</a>
                        @endif
                    </div>
                </div>
            @endforeach
        </section>
    </details>
@endif

@if ($rows !== [])
    <details class="group/worksheet mt-4 rounded-xl border border-slate-200 bg-slate-50/40">
        <summary class="flex cursor-pointer list-none items-center justify-between gap-2 rounded-xl px-3.5 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-100/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-700 [&::-webkit-details-marker]:hidden">
            <span>Worksheet results ({{ count($rows) }})</span>
            <x-icon name="chevron-down" class="h-4 w-4 text-slate-400 transition group-open/worksheet:rotate-180" />
        </summary>
        <section aria-label="Worksheet results" class="space-y-2.5 border-t border-slate-200/70 p-3.5">
            <div class="flex flex-wrap items-center justify-between gap-2">
                <p class="text-xs leading-relaxed text-amber-900">Recorded worksheet values and qualifications are shown as supplied. These provisional entries do not establish current safety or an official hazard assessment.</p>
                <div class="flex flex-wrap items-center gap-3 text-xs">
                    @foreach (array_unique(array_column($rows, 'source_id')) as $sourceId)
                        <a href="{{ route('knowledge.document', ['source' => $sourceId], false) }}" target="_blank" rel="noopener noreferrer" class="font-semibold text-teal-800 underline decoration-teal-800/30 underline-offset-2 hover:text-teal-950">Download XLSX</a>
                    @endforeach
                </div>
            </div>
            @if (count($rows) > 6)
                <div class="flex flex-wrap items-center gap-2">
                    <label for="{{ $prefix }}-filter" class="sr-only">Filter barangays in this table</label>
                    <input id="{{ $prefix }}-filter" type="search" data-worksheet-filter="{{ $prefix }}-table" placeholder="Filter barangays..." class="field w-full max-w-xs">
                    <span data-worksheet-count="{{ $prefix }}-table" class="text-xs text-slate-500">Showing {{ count($rows) }} of {{ count($rows) }}</span>
                </div>
            @endif
            <p class="text-xs text-slate-500 sm:hidden">Scroll the table sideways for all columns, and down for more entries.</p>
            <div tabindex="0" role="region" aria-label="Worksheet results table; scroll for all entries" class="max-h-[36rem] overflow-auto rounded-xl border border-slate-200 bg-white">
                <table id="{{ $prefix }}-table" class="w-full min-w-[34rem] border-collapse text-left text-xs">
                    <thead><tr class="bg-slate-100 text-slate-700">
                        @foreach (['Barangay', 'Hazard', 'Recorded value and qualifications', 'Reference'] as $heading)
                            <th scope="col" class="sticky top-0 z-10 border-b border-slate-200 bg-slate-100 px-3 py-2 font-semibold">{{ $heading }}</th>
                        @endforeach
                    </tr></thead>
                    <tbody class="divide-y divide-slate-200">
                        @foreach ($rows as $row)
                            <tr data-worksheet-row="{{ strtolower($row['barangay'].' '.$row['hazard'].' '.$row['value']) }}" class="align-top even:bg-slate-50/80">
                                <th scope="row" class="px-3 py-3 font-semibold text-slate-900">{{ $row['barangay'] }}</th>
                                <td class="px-3 py-3 text-slate-700">{{ $row['hazard'] }}</td>
                                <td class="px-3 py-3">
                                    <p class="whitespace-pre-wrap font-medium text-slate-900"><span class="{{ $riskBadgeClass($row['value']) }}">{{ $row['value'] }}</span></p>
                                    @if ($row['note'] !== '')<p class="mt-1.5 whitespace-pre-wrap leading-relaxed text-slate-600">{{ $row['note'] }}</p>@endif
                                </td>
                                <td class="whitespace-nowrap px-3 py-3"><a data-citation-link href="#{{ $prefix }}-citation-{{ $row['citation'] }}" class="font-semibold text-teal-800 underline decoration-teal-800/30 underline-offset-2 hover:text-teal-950">Row {{ $row['row'] }} [{{ $row['citation'] }}]</a></td>
                            </tr>
                        @endforeach
                    </tbody>
                </table>
            </div>
        </section>
    </details>
@endif

@if ($maps !== [])
    <section aria-label="Local reference maps" class="mt-4 space-y-3">
        <h3 class="text-sm font-bold text-slate-900">Local reference maps</h3>
        <div class="grid gap-3 sm:grid-cols-2">
            @foreach ($maps as $map)
                @php $mapUrl = route('knowledge.map', ['map' => $map['id']], false); @endphp
                <figure class="overflow-hidden rounded-xl border border-slate-200 bg-white">
                    <a href="{{ $mapUrl }}" target="_blank" rel="noopener noreferrer" aria-label="Enlarge {{ $map['title'] }}" class="block bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-teal-700">
                        <img src="{{ $mapUrl }}" alt="{{ $map['alt'] }}" loading="lazy" class="h-52 w-full object-contain">
                    </a>
                    <figcaption class="space-y-2 p-3">
                        <p class="text-sm font-semibold text-slate-900">{{ $map['title'] }}</p>
                        @if ($map['note'] !== '')<p class="text-xs leading-relaxed text-slate-600">{{ $map['note'] }}</p>@endif
                        <a href="{{ $mapUrl }}" target="_blank" rel="noopener noreferrer" class="inline-block text-xs font-semibold text-teal-800 underline decoration-teal-800/30 underline-offset-2 hover:text-teal-950">Enlarge map</a>
                    </figcaption>
                </figure>
            @endforeach
        </div>
    </section>
@endif
