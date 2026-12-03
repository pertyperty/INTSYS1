<?php

namespace App\Support;

use Illuminate\Support\HtmlString;

/**
 * Strict, XSS-safe Markdown renderer for SANDIG assistant messages.
 *
 * Raw HTML is always escaped first; only safe structural Markdown blocks
 * (headings, paragraphs, lists, blockquotes, horizontal rules, and pipe tables)
 * and safe inline spans (bold, italic, inline code, HTTPS links, sup/sub) are emitted.
 */
final class SafeMarkdown
{
    public static function toHtml(string $markdown): HtmlString
    {
        $normalized = str_replace(["\r\n", "\r"], "\n", trim($markdown));
        if ($normalized === '') {
            return new HtmlString('');
        }

        $lines = explode("\n", $normalized);
        $count = count($lines);
        $html = [];
        $i = 0;

        while ($i < $count) {
            $line = $lines[$i];
            $trimmed = trim($line);

            if ($trimmed === '') {
                $i++;

                continue;
            }

            // Horizontal rule
            if (preg_match('/^(?:---+|\*\*\*+|___+)$/', $trimmed) === 1) {
                $html[] = '<hr>';
                $i++;

                continue;
            }

            // Heading (# to ####)
            if (preg_match('/^(#{1,4})\s+(.+)$/', $trimmed, $m) === 1) {
                $level = min(4, max(3, strlen($m[1]) + 1));
                $html[] = '<h'.$level.'>'.self::inline($m[2]).'</h'.$level.'>';
                $i++;

                continue;
            }

            // Markdown pipe table (header row + separator row)
            if (
                str_contains($trimmed, '|')
                && $i + 1 < $count
                && self::isTableSeparator($lines[$i + 1])
            ) {
                $headers = self::splitTableRow($trimmed);
                $i += 2;
                $rows = [];
                while ($i < $count && trim($lines[$i]) !== '' && str_contains($lines[$i], '|')) {
                    $rows[] = self::splitTableRow($lines[$i]);
                    $i++;
                }
                $html[] = self::renderTable($headers, $rows);

                continue;
            }

            // Blockquote
            if (str_starts_with($trimmed, '>')) {
                $quoteLines = [];
                while ($i < $count && str_starts_with(trim($lines[$i]), '>')) {
                    $quoteLines[] = ltrim(substr(trim($lines[$i]), 1));
                    $i++;
                }
                $html[] = '<blockquote>'.implode('<br>', array_map([self::class, 'inline'], $quoteLines)).'</blockquote>';

                continue;
            }

            // Unordered list (-, *, •)
            if (preg_match('/^(?:[-*•])\s+(.+)$/u', $trimmed) === 1) {
                $items = [];
                while ($i < $count && preg_match('/^(?:[-*•])\s+(.+)$/u', trim($lines[$i]), $m) === 1) {
                    $items[] = '<li>'.self::inline($m[1]).'</li>';
                    $i++;
                }
                $html[] = '<ul>'.implode('', $items).'</ul>';

                continue;
            }

            // Ordered list (1. / 1))
            if (preg_match('/^\d+[.)]\s+(.+)$/', $trimmed) === 1) {
                $items = [];
                while ($i < $count && preg_match('/^\d+[.)]\s+(.+)$/', trim($lines[$i]), $m) === 1) {
                    $items[] = '<li>'.self::inline($m[1]).'</li>';
                    $i++;
                }
                $html[] = '<ol>'.implode('', $items).'</ol>';

                continue;
            }

            // Paragraph (collect consecutive plain lines)
            $paraLines = [];
            while ($i < $count) {
                $cur = trim($lines[$i]);
                if (
                    $cur === ''
                    || preg_match('/^(#{1,4}\s+|[-*•]\s+|\d+[.)]\s+|>|---+|\*\*\*+|___+)/u', $cur) === 1
                    || (str_contains($cur, '|') && $i + 1 < $count && self::isTableSeparator($lines[$i + 1]))
                ) {
                    break;
                }
                $paraLines[] = self::inline($cur);
                $i++;
            }
            $html[] = '<p>'.implode('<br>', $paraLines).'</p>';
        }

        return new HtmlString(implode("\n", $html));
    }

    private static function isTableSeparator(string $line): bool
    {
        $trimmed = trim($line);

        return $trimmed !== ''
            && str_contains($trimmed, '-')
            && preg_match('/^\|?[\s:]*-{3,}[\s:]*(?:\|[\s:]*-{3,}[\s:]*)+\|?$/', $trimmed) === 1;
    }

    /** @return list<string> */
    private static function splitTableRow(string $line): array
    {
        $trimmed = trim($line);
        if (str_starts_with($trimmed, '|')) {
            $trimmed = substr($trimmed, 1);
        }
        if (str_ends_with($trimmed, '|') && ! str_ends_with($trimmed, '\\|')) {
            $trimmed = substr($trimmed, 0, -1);
        }
        $cells = preg_split('/(?<!\\\\)\|/', $trimmed) ?: [];

        return array_map(static fn (string $cell): string => trim(str_replace('\\|', '|', $cell)), $cells);
    }

    /**
     * @param  list<string>  $headers
     * @param  list<list<string>>  $rows
     */
    private static function renderTable(array $headers, array $rows): string
    {
        $colCount = count($headers);
        $thead = '<thead><tr>'.implode('', array_map(
            static fn (string $h): string => '<th scope="col">'.self::inline($h).'</th>',
            $headers,
        )).'</tr></thead>';

        $tbodyRows = [];
        foreach ($rows as $row) {
            $padded = array_pad(array_slice($row, 0, $colCount), $colCount, '');
            $cells = array_map(
                static fn (string $cell): string => '<td>'.self::inline($cell).'</td>',
                $padded,
            );
            $tbodyRows[] = '<tr>'.implode('', $cells).'</tr>';
        }

        return '<div class="sandig-table-wrap" tabindex="0" role="region" aria-label="Formatted table">'
            .'<table>'.$thead.'<tbody>'.implode('', $tbodyRows).'</tbody></table>'
            .'</div>';
    }

    private static function inline(string $text): string
    {
        // Escape all HTML first so user/model HTML tags are never interpreted.
        $escaped = htmlspecialchars($text, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');

        // Protect inline code spans before applying emphasis/link replacements.
        $codePlaceholders = [];
        $escaped = (string) preg_replace_callback('/`([^`\n]+)`/', static function (array $m) use (&$codePlaceholders): string {
            $key = "\x00CODE".count($codePlaceholders)."\x00";
            $codePlaceholders[$key] = '<code>'.$m[1].'</code>';

            return $key;
        }, $escaped);

        // Safe HTTPS-only Markdown links [label](https://...)
        $escaped = (string) preg_replace_callback(
            '/\[([^\]\n]+)\]\((https:\/\/[^\s()<>]+)\)/',
            static fn (array $m): string => '<a href="'.$m[2].'" target="_blank" rel="noopener noreferrer">'.$m[1].'</a>',
            $escaped,
        );

        // Explicit ^(sup) and _(sub) markers
        $escaped = (string) preg_replace('/\^\(([^()\n]{1,24})\)/', '<sup>$1</sup>', $escaped);
        $escaped = (string) preg_replace('/_\(([^()\n]{1,24})\)/', '<sub>$1</sub>', $escaped);

        // Bold **text**
        $escaped = (string) preg_replace('/\*\*([^*\n]+)\*\*/', '<strong>$1</strong>', $escaped);

        // Italic *text* (avoid matching mid-word asterisks)
        $escaped = (string) preg_replace('/(?<!\w)\*([^*\n]+)\*(?!\w)/', '<em>$1</em>', $escaped);

        if ($codePlaceholders !== []) {
            $escaped = strtr($escaped, $codePlaceholders);
        }

        return $escaped;
    }
}
