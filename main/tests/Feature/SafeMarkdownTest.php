<?php

use App\Support\SafeMarkdown;

test('renders headings, lists, inline emphasis, superscripts, and tables safely', function () {
    $md = <<<'MD'
### Barangay Profile
- **PSGC Code:** `1430300050`
- *Area:* 57.7 km^(2) and CO_(2)

| Barangay | Landslide |
| --- | --- |
| Irisan | Moderate |
| Camp 7 | Low |

See [PAGASA](https://www.pagasa.dost.gov.ph/).
MD;

    $html = (string) SafeMarkdown::toHtml($md);

    expect($html)
        ->toContain('<h4>Barangay Profile</h4>')
        ->toContain('<ul><li><strong>PSGC Code:</strong> <code>1430300050</code></li>')
        ->toContain('<em>Area:</em> 57.7 km<sup>2</sup> and CO<sub>2</sub>')
        ->toContain('<div class="sandig-table-wrap"')
        ->toContain('<th scope="col">Barangay</th>')
        ->toContain('<td>Irisan</td><td>Moderate</td>')
        ->toContain('<a href="https://www.pagasa.dost.gov.ph/" target="_blank" rel="noopener noreferrer">PAGASA</a>');
});

test('escapes raw html and rejects non-https markdown links', function () {
    $md = '<script>alert(1)</script> **Safe** [bad](javascript:alert(1)) <img src=x onerror=alert(2)>';
    $html = (string) SafeMarkdown::toHtml($md);

    expect($html)
        ->toContain('&lt;script&gt;alert(1)&lt;/script&gt;')
        ->toContain('<strong>Safe</strong>')
        ->toContain('&lt;img src=x onerror=alert(2)&gt;')
        ->not->toContain('<script>')
        ->not->toContain('href="javascript:');
});
