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

export const renderKnowledgeEvidence = (container, payload, { prefix, documentTemplate, mapTemplate, bindCopyButton }) => {
    container.replaceChildren();
    const citations = payload.citations ?? [];
    const quotes = payload.source_quotes ?? [];
    const rows = payload.worksheet_results ?? [];
    const maps = payload.maps ?? [];

    if (quotes.length) {
        const section = element('section', 'mt-4 space-y-3');
        section.setAttribute('aria-label', 'Exact source quotes');
        section.append(element('h3', 'text-sm font-bold text-slate-900', 'Exact source quotes'));
        section.append(element('p', 'text-xs leading-relaxed text-slate-600', 'Open the cited PDF page or worksheet, then use Ctrl+F or Cmd+F with the search phrase. PDF text layout can affect search matches.'));
        quotes.forEach((quote) => {
            const cite = citations[quote.citation - 1];
            if (!cite) return;
            const card = element('div', 'rounded-xl border border-teal-200 bg-teal-50/40 p-3.5');
            const sourceLine = element('p', 'text-xs font-medium text-slate-700');
            const locator = cite.page ? ` · PDF page ${cite.page}` : (cite.section ? ` · ${cite.section}` : '');
            sourceLine.append(citationLink(prefix, quote.citation, `[${quote.citation}] ${cite.title}${locator}`));
            card.append(sourceLine, element('blockquote', 'mt-2 whitespace-pre-wrap break-words border-l-2 border-teal-500 pl-3 text-sm leading-relaxed text-slate-900', quote.text));
            const search = element('p', 'mt-3 text-xs text-slate-600', 'Search phrase: ');
            search.append(element('code', 'break-words font-mono text-slate-800', quote.search_text));
            const actions = element('div', 'mt-3 flex flex-wrap items-center gap-2 text-xs');
            actions.append(copyButton('Copy quote', quote.text, bindCopyButton), copyButton('Copy search phrase', quote.search_text, bindCopyButton));
            const fileLink = documentLink(cite, documentTemplate);
            if (fileLink) actions.append(fileLink);
            card.append(search, actions);
            section.append(card);
        });
        container.append(section);
    }

    if (rows.length) {
        const section = element('section', 'mt-4 space-y-2');
        section.setAttribute('aria-label', 'Worksheet results');
        section.append(element('h3', 'text-sm font-bold text-slate-900', `Worksheet results (${rows.length})`));
        section.append(element('p', 'text-xs leading-relaxed text-amber-900', 'Recorded worksheet values and qualifications are shown as supplied. These provisional entries do not establish current safety or an official hazard assessment.'));
        const downloads = element('div', 'flex flex-wrap gap-3 text-xs');
        [...new Set(rows.map(row => row.source_id))].forEach((sourceId) => {
            const cite = citations.find(item => item.source_id === sourceId && item.source_type === 'worksheet');
            const link = documentLink(cite, documentTemplate);
            if (link) downloads.append(link);
        });
        section.append(downloads);
        section.append(element('p', 'text-xs text-slate-500 sm:hidden', 'Scroll the table sideways for all columns, and down for more entries.'));
        const wrapper = element('div', 'max-h-[36rem] overflow-auto rounded-xl border border-slate-200');
        wrapper.tabIndex = 0;
        wrapper.setAttribute('role', 'region');
        wrapper.setAttribute('aria-label', 'Worksheet results table; scroll for all entries');
        const table = element('table', 'w-full min-w-[34rem] border-collapse text-left text-xs');
        const head = document.createElement('thead');
        const header = element('tr', 'bg-slate-100 text-slate-700');
        ['Barangay', 'Hazard', 'Recorded value and qualifications', 'Reference'].forEach((title) => {
            const th = element('th', 'px-3 py-2 font-semibold', title);
            th.scope = 'col';
            header.append(th);
        });
        head.append(header);
        const body = element('tbody', 'divide-y divide-slate-200');
        rows.forEach((row) => {
            const tr = element('tr', 'align-top even:bg-slate-50');
            const name = element('th', 'px-3 py-3 font-semibold text-slate-900', row.barangay);
            name.scope = 'row';
            const value = element('td', 'px-3 py-3');
            value.append(element('p', 'whitespace-pre-wrap font-medium text-slate-900', row.value));
            if (row.note) value.append(element('p', 'mt-1 whitespace-pre-wrap leading-relaxed text-slate-600', row.note));
            const reference = element('td', 'whitespace-nowrap px-3 py-3');
            reference.append(citationLink(prefix, row.citation, `Row ${row.row} [${row.citation}]`));
            tr.append(name, element('td', 'px-3 py-3 text-slate-700', row.hazard), value, reference);
            body.append(tr);
        });
        table.append(head, body);
        wrapper.append(table);
        section.append(wrapper);
        container.append(section);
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
