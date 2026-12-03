/**
 * Pure-DOM, XSS-safe Markdown renderer for SANDIG streaming and completed replies.
 *
 * Never uses innerHTML: every text segment is inserted via textContent / createTextNode
 * and only explicit HTTPS links are turned into anchors.
 */

const isTableSeparator = (line) => {
    const trimmed = line.trim();
    return trimmed !== '' && trimmed.includes('-') && /^\|?[\s:]*-{3,}[\s:]*(?:\|[\s:]*-{3,}[\s:]*)+\|?$/.test(trimmed);
};

const splitTableRow = (line) => {
    let trimmed = line.trim();
    if (trimmed.startsWith('|')) trimmed = trimmed.slice(1);
    if (trimmed.endsWith('|') && !trimmed.endsWith('\\|')) trimmed = trimmed.slice(0, -1);
    const cells = [];
    let current = '';
    for (let i = 0; i < trimmed.length; i++) {
        if (trimmed[i] === '\\' && trimmed[i + 1] === '|') {
            current += '|';
            i++;
        } else if (trimmed[i] === '|') {
            cells.push(current.trim());
            current = '';
        } else {
            current += trimmed[i];
        }
    }
    cells.push(current.trim());
    return cells;
};

const appendInline = (parent, text) => {
    const tokenRegex = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\[[^\]\n]+\]\(https:\/\/[^\s()<>]+\)|\^\([^()\n]{1,24}\)|_\([^()\n]{1,24}\)|(?<!\w)\*[^*\n]+\*(?!\w))/g;
    let lastIndex = 0;
    let match;

    while ((match = tokenRegex.exec(text)) !== null) {
        if (match.index > lastIndex) {
            parent.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
        }
        const token = match[0];
        if (token.startsWith('`') && token.endsWith('`')) {
            const code = document.createElement('code');
            code.textContent = token.slice(1, -1);
            parent.appendChild(code);
        } else if (token.startsWith('**') && token.endsWith('**')) {
            const strong = document.createElement('strong');
            appendInline(strong, token.slice(2, -2));
            parent.appendChild(strong);
        } else if (token.startsWith('[') && token.includes('](https://')) {
            const linkMatch = /^\[([^\]\n]+)\]\((https:\/\/[^\s()<>]+)\)$/.exec(token);
            if (linkMatch) {
                const a = document.createElement('a');
                a.href = linkMatch[2];
                a.target = '_blank';
                a.rel = 'noopener noreferrer';
                a.textContent = linkMatch[1];
                parent.appendChild(a);
            } else {
                parent.appendChild(document.createTextNode(token));
            }
        } else if (token.startsWith('^(') && token.endsWith(')')) {
            const sup = document.createElement('sup');
            sup.textContent = token.slice(2, -1);
            parent.appendChild(sup);
        } else if (token.startsWith('_(') && token.endsWith(')')) {
            const sub = document.createElement('sub');
            sub.textContent = token.slice(2, -1);
            parent.appendChild(sub);
        } else if (token.startsWith('*') && token.endsWith('*')) {
            const em = document.createElement('em');
            appendInline(em, token.slice(1, -1));
            parent.appendChild(em);
        } else {
            parent.appendChild(document.createTextNode(token));
        }
        lastIndex = tokenRegex.lastIndex;
    }

    if (lastIndex < text.length) {
        parent.appendChild(document.createTextNode(text.slice(lastIndex)));
    }
};

const buildTable = (headers, rows) => {
    const wrap = document.createElement('div');
    wrap.className = 'sandig-table-wrap';
    wrap.tabIndex = 0;
    wrap.setAttribute('role', 'region');
    wrap.setAttribute('aria-label', 'Formatted table');

    const table = document.createElement('table');
    const thead = document.createElement('thead');
    const trHead = document.createElement('tr');
    headers.forEach((h) => {
        const th = document.createElement('th');
        th.scope = 'col';
        appendInline(th, h);
        trHead.appendChild(th);
    });
    thead.appendChild(trHead);

    const tbody = document.createElement('tbody');
    rows.forEach((row) => {
        const tr = document.createElement('tr');
        for (let c = 0; c < headers.length; c++) {
            const td = document.createElement('td');
            appendInline(td, row[c] ?? '');
            tr.appendChild(td);
        }
        tbody.appendChild(tr);
    });

    table.append(thead, tbody);
    wrap.appendChild(table);
    return wrap;
};

export const renderSafeMarkdown = (container, markdown) => {
    const raw = String(markdown ?? '');
    container.dataset.rawText = raw;
    container.replaceChildren();

    const normalized = raw.replace(/\r\n?/g, '\n').trim();
    if (!normalized) {
        return;
    }

    const lines = normalized.split('\n');
    const frag = document.createDocumentFragment();
    let i = 0;

    while (i < lines.length) {
        const trimmed = lines[i].trim();
        if (!trimmed) {
            i++;
            continue;
        }

        if (/^(?:---+|\*\*\*+|___+)$/.test(trimmed)) {
            frag.appendChild(document.createElement('hr'));
            i++;
            continue;
        }

        const headingMatch = /^(#{1,4})\s+(.+)$/.exec(trimmed);
        if (headingMatch) {
            const level = Math.min(4, Math.max(3, headingMatch[1].length + 1));
            const h = document.createElement(`h${level}`);
            appendInline(h, headingMatch[2]);
            frag.appendChild(h);
            i++;
            continue;
        }

        if (trimmed.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
            const headers = splitTableRow(trimmed);
            i += 2;
            const rows = [];
            while (i < lines.length && lines[i].trim() !== '' && lines[i].includes('|')) {
                rows.push(splitTableRow(lines[i]));
                i++;
            }
            frag.appendChild(buildTable(headers, rows));
            continue;
        }

        if (trimmed.startsWith('>')) {
            const bq = document.createElement('blockquote');
            let first = true;
            while (i < lines.length && lines[i].trim().startsWith('>')) {
                if (!first) bq.appendChild(document.createElement('br'));
                appendInline(bq, lines[i].trim().slice(1).trimStart());
                first = false;
                i++;
            }
            frag.appendChild(bq);
            continue;
        }

        if (/^(?:[-*•])\s+(.+)$/.test(trimmed)) {
            const ul = document.createElement('ul');
            while (i < lines.length) {
                const m = /^(?:[-*•])\s+(.+)$/.exec(lines[i].trim());
                if (!m) break;
                const li = document.createElement('li');
                appendInline(li, m[1]);
                ul.appendChild(li);
                i++;
            }
            frag.appendChild(ul);
            continue;
        }

        if (/^\d+[.)]\s+(.+)$/.test(trimmed)) {
            const ol = document.createElement('ol');
            while (i < lines.length) {
                const m = /^\d+[.)]\s+(.+)$/.exec(lines[i].trim());
                if (!m) break;
                const li = document.createElement('li');
                appendInline(li, m[1]);
                ol.appendChild(li);
                i++;
            }
            frag.appendChild(ol);
            continue;
        }

        const p = document.createElement('p');
        let first = true;
        while (i < lines.length) {
            const cur = lines[i].trim();
            if (
                !cur
                || /^(?:#{1,4}\s+|[-*•]\s+|\d+[.)]\s+|>|---+|\*\*\*+|___+)/.test(cur)
                || (cur.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
            ) {
                break;
            }
            if (!first) p.appendChild(document.createElement('br'));
            appendInline(p, cur);
            first = false;
            i++;
        }
        frag.appendChild(p);
    }

    container.appendChild(frag);
};
