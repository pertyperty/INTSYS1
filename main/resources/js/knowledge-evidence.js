import { renderSafeMarkdown } from './markdown';

const SOURCE_ID = /^[a-z0-9][a-z0-9-]{0,63}$/;
const MAP_IDS = new Set(['landslide', 'seismic', 'sinkhole', 'forest-fire', 'physical-environmental', 'fault-lines']);
const linkClass = 'font-semibold text-teal-800 underline decoration-teal-800/30 underline-offset-2 hover:text-teal-950';
const buttonClass = 'btn btn-secondary px-2.5 py-1.5 text-xs';

const element = (tag, className = '', text = '') => {
    const node = document.createElement(tag);
    node.className = className;
    node.textContent = text;
    return node;
};

const riskBadgeClassFor = (value) => {
    const lower = String(value ?? '').split('(')[0].trim().toLowerCase();
    if (lower.includes('not classified') || lower.includes('not assessed') || lower.includes('needs validation')) {
        return 'risk-badge risk-badge-neutral';
    }
    if (lower.includes('very high')) return 'risk-badge risk-badge-very-high';
    if (lower.includes('moderate') && lower.includes('high')) return 'risk-badge risk-badge-moderate-high';
    if (lower.includes('high')) return 'risk-badge risk-badge-high';
    if (lower.includes('moderate') || lower.includes('medium')) return 'risk-badge risk-badge-moderate';
    if (lower.includes('very low')) return 'risk-badge risk-badge-very-low';
    if (lower.includes('low')) return 'risk-badge risk-badge-low';
    return 'risk-badge risk-badge-neutral';
};

const localAssetUrl = (template, id) => template?.startsWith('/') && SOURCE_ID.test(id)
    ? template.replace('asset-placeholder', encodeURIComponent(id)) : null;

export const documentUrl = (citation, template) => {
    if (citation?.kind !== 'indexed_document') return null;
    const url = localAssetUrl(template, citation.source_id);
    if (!url) return null;
    if (citation.source_type === 'worksheet') return url;
    return Number.isInteger(citation.page) && citation.page > 0 ? `${url}#page=${citation.page}` : null;
};

export const documentLink = (citation, template) => {
    const url = documentUrl(citation, template);
    if (!url) return null;
    const link = element('a', linkClass, citation.source_type === 'worksheet' ? 'Download XLSX' : `Open PDF at page ${citation.page}`);
    link.href = url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    return link;
};

const citationLink = (prefix, number, text) => {
    const link = element('a', linkClass, text);
    link.href = `#${prefix}-citation-${number}`;
    link.dataset.citationLink = '';
    return link;
};

const copyButton = (label, text, bindCopyButton) => {
    const button = element('button', buttonClass);
    button.type = 'button';
    const span = element('span', '', label);
    span.dataset.copyLabel = '';
    span.setAttribute('aria-live', 'polite');
    button.append(span);
    bindCopyButton(button, () => text);
    return button;
};

export const bindWorksheetFilter = (input) => {
    if (!input || input.dataset.filterBound === 'true') return;
    input.dataset.filterBound = 'true';
    const tableId = input.dataset.worksheetFilter;
    const table = tableId ? document.getElementById(tableId) : null;
    const counter = tableId ? document.querySelector(`[data-worksheet-count="${tableId}"]`) : null;
    if (!table) return;
    const trList = [...table.querySelectorAll('tbody tr[data-worksheet-row]')];
    const total = trList.length;
    input.addEventListener('input', () => {
        const query = input.value.trim().toLowerCase();
        let shown = 0;
        trList.forEach((tr) => {
            const match = !query || (tr.dataset.worksheetRow ?? '').includes(query);
            tr.hidden = !match;
            if (match) shown++;
        });
        if (counter) {
            counter.textContent = `Showing ${shown} of ${total}`;
        }
    });
};

export const renderKnowledgeEvidence = (container, payload, { prefix, documentTemplate, mapTemplate, bindCopyButton }) => {
    container.replaceChildren();
    const citations = payload.citations ?? [];
    const quotes = payload.source_quotes ?? [];
    const rows = payload.worksheet_results ?? [];
    const maps = payload.maps ?? [];

    if (quotes.length) {
        const details = element('details', 'group/quotes mt-4 rounded-xl border border-teal-200 bg-teal-50/30');
        const summary = element('summary', 'flex cursor-pointer list-none items-center justify-between gap-2 rounded-xl px-3.5 py-2.5 text-xs font-semibold text-teal-900 hover:bg-teal-50');
        summary.textContent = `Exact source quotes (${quotes.length})`;
        details.append(summary);

        const section = element('section', 'space-y-3 border-t border-teal-200/70 p-3.5');
        section.setAttribute('aria-label', 'Exact source quotes');
        section.append(element('p', 'text-xs leading-relaxed text-slate-600', 'Open the cited PDF page or worksheet, then use Ctrl+F or Cmd+F with the search phrase. PDF text layout can affect search matches.'));
        quotes.forEach((quote) => {
            const cite = citations[quote.citation - 1];
            if (!cite) return;
            const card = element('div', 'rounded-xl border border-teal-200 bg-white p-3.5');
            const sourceLine = element('p', 'text-xs font-medium text-slate-700');
            const locator = cite.page ? ` · PDF page ${cite.page}` : (cite.section ? ` · ${cite.section}` : '');
            sourceLine.append(citationLink(prefix, quote.citation, `[${quote.citation}] ${cite.title}${locator}`));
            const quoteBody = element('div', 'sandig-prose mt-2 break-words border-l-2 border-teal-500 pl-3 text-sm leading-relaxed text-slate-900');
            renderSafeMarkdown(quoteBody, quote.text);
            card.append(sourceLine, quoteBody);
            const search = element('p', 'mt-3 text-xs text-slate-600', 'Search phrase: ');
            search.append(element('code', 'break-words font-mono text-slate-800', quote.search_text));
            const actions = element('div', 'mt-3 flex flex-wrap items-center gap-2 text-xs');
            actions.append(copyButton('Copy quote', quote.text, bindCopyButton), copyButton('Copy search phrase', quote.search_text, bindCopyButton));
            const fileLink = documentLink(cite, documentTemplate);
            if (fileLink) actions.append(fileLink);
            card.append(search, actions);
            section.append(card);
        });
        details.append(section);
        container.append(details);
    }

    if (rows.length) {
        const details = element('details', 'group/worksheet mt-4 rounded-xl border border-slate-200 bg-slate-50/40');
        const summary = element('summary', 'flex cursor-pointer list-none items-center justify-between gap-2 rounded-xl px-3.5 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-100/70');
        summary.textContent = `Worksheet results (${rows.length})`;
        details.append(summary);

        const section = element('section', 'space-y-2.5 border-t border-slate-200/70 p-3.5');
        section.setAttribute('aria-label', 'Worksheet results');

        const headerRow = element('div', 'flex flex-wrap items-center justify-between gap-2');
        headerRow.append(element('p', 'text-xs leading-relaxed text-amber-900', 'Recorded worksheet values and qualifications are shown as supplied. These provisional entries do not establish current safety or an official hazard assessment.'));
        const downloads = element('div', 'flex flex-wrap items-center gap-3 text-xs');
        [...new Set(rows.map(row => row.source_id))].forEach((sourceId) => {
            const cite = citations.find(item => item.source_id === sourceId && item.source_type === 'worksheet');
            const link = documentLink(cite, documentTemplate);
            if (link) downloads.append(link);
        });
        headerRow.append(downloads);
        section.append(headerRow);

        const tableId = `${prefix}-table`;
        let filterInput = null;
        if (rows.length > 6) {
            const filterBar = element('div', 'flex flex-wrap items-center gap-2');
            filterInput = element('input', 'field w-full max-w-xs');
            filterInput.type = 'search';
            filterInput.placeholder = 'Filter barangays...';
            filterInput.setAttribute('aria-label', 'Filter barangays in this table');
            filterInput.dataset.worksheetFilter = tableId;
            const counter = element('span', 'text-xs text-slate-500', `Showing ${rows.length} of ${rows.length}`);
            counter.dataset.worksheetCount = tableId;
            filterBar.append(filterInput, counter);
            section.append(filterBar);
        }

        section.append(element('p', 'text-xs text-slate-500 sm:hidden', 'Scroll the table sideways for all columns, and down for more entries.'));
        const wrapper = element('div', 'max-h-[36rem] overflow-auto rounded-xl border border-slate-200 bg-white');
        wrapper.tabIndex = 0;
        wrapper.setAttribute('role', 'region');
        wrapper.setAttribute('aria-label', 'Worksheet results table; scroll for all entries');
        const table = element('table', 'w-full min-w-[34rem] border-collapse text-left text-xs');
        table.id = tableId;
        const head = document.createElement('thead');
        const header = element('tr', 'bg-slate-100 text-slate-700');
        ['Barangay', 'Hazard', 'Recorded value and qualifications', 'Reference'].forEach((title) => {
            const th = element('th', 'sticky top-0 z-10 border-b border-slate-200 bg-slate-100 px-3 py-2 font-semibold', title);
            th.scope = 'col';
            header.append(th);
        });
        head.append(header);
        const body = element('tbody', 'divide-y divide-slate-200');
        rows.forEach((row) => {
            const tr = element('tr', 'align-top even:bg-slate-50/80');
            tr.dataset.worksheetRow = `${row.barangay ?? ''} ${row.hazard ?? ''} ${row.value ?? ''}`.toLowerCase();
            const name = element('th', 'px-3 py-3 font-semibold text-slate-900', row.barangay);
            name.scope = 'row';
            const value = element('td', 'px-3 py-3');
            const valP = element('p', 'whitespace-pre-wrap font-medium text-slate-900');
            valP.append(element('span', riskBadgeClassFor(row.value), row.value));
            value.append(valP);
            if (row.note) value.append(element('p', 'mt-1.5 whitespace-pre-wrap leading-relaxed text-slate-600', row.note));
            const reference = element('td', 'whitespace-nowrap px-3 py-3');
            reference.append(citationLink(prefix, row.citation, `Row ${row.row} [${row.citation}]`));
            tr.append(name, element('td', 'px-3 py-3 text-slate-700', row.hazard), value, reference);
            body.append(tr);
        });
        table.append(head, body);
        wrapper.append(table);
        section.append(wrapper);
        details.append(section);
        container.append(details);
        if (filterInput) {
            bindWorksheetFilter(filterInput);
        }
    }

    if (maps.length) {
        const section = element('section', 'mt-4 space-y-3');
        section.setAttribute('aria-label', 'Local reference maps');
        section.append(element('h3', 'text-sm font-bold text-slate-900', 'Local reference maps'));
        const grid = element('div', 'grid gap-3 sm:grid-cols-2');
        maps.forEach((map) => {
            if (!MAP_IDS.has(map.id)) return;
            const url = localAssetUrl(mapTemplate, map.id);
            if (!url) return;
            const figure = element('figure', 'overflow-hidden rounded-xl border border-slate-200 bg-white');
            const link = element('a', 'block bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-teal-700');
            link.href = url;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            link.setAttribute('aria-label', `Enlarge ${map.title}`);
            const img = element('img', 'h-52 w-full object-contain');
            img.src = url;
            img.alt = map.alt;
            img.loading = 'lazy';
            link.append(img);
            const caption = element('figcaption', 'space-y-2 p-3');
            caption.append(element('p', 'text-sm font-semibold text-slate-900', map.title));
            if (map.note) caption.append(element('p', 'text-xs leading-relaxed text-slate-600', map.note));
            const enlarge = element('a', `inline-block text-xs ${linkClass}`, 'Enlarge map');
            enlarge.href = url;
            enlarge.target = '_blank';
            enlarge.rel = 'noopener noreferrer';
            caption.append(enlarge);
            figure.append(link, caption);
            grid.append(figure);
        });
        section.append(grid);
        container.append(section);
    }
};
