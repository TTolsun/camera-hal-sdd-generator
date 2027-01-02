/* Both reader and print views use the same SVG crop and Mermaid measurements. */
function prepareDiagram(diagram) {
  let heading = diagram.previousElementSibling;
  while (heading && !/^H[1-6]$/.test(heading.tagName)) heading = heading.previousElementSibling;
  layoutProcessDiagram(diagram, heading);
  return heading;
}

async function configureMermaid(mermaid) {
  const style = getComputedStyle(document.documentElement);
  const token = name => style.getPropertyValue('--diagram-' + name).trim();
  const fontFamily = token('font') || 'sans-serif';
  const fontSize = token('size') || '14px';
  await document.fonts.load(fontSize + ' ' + fontFamily, 'Camera 한글');
  mermaid.initialize({startOnLoad: false, securityLevel: 'strict', theme: 'base',
    themeVariables: {background: '#ffffff', primaryColor: token('fill'), primaryTextColor: '#17201e',
      primaryBorderColor: token('border'), lineColor: token('edge'), secondaryColor: '#f6f7f8',
      tertiaryColor: '#ffffff', edgeLabelBackground: '#ffffff', fontFamily, fontSize},
    flowchart: {htmlLabels: false, curve: 'basis', nodeSpacing: 38, rankSpacing: 65, padding: 16}});
}

function layoutProcessDiagram(diagram, heading) {
  const svg = diagram.querySelector(':scope > svg.sdd-process[data-view]');
  if (!svg) return;

  // Count rendered steps and label lines, including edge explanations.
  const nodes = svg.querySelectorAll('.node').length;
  const lines = svg.querySelectorAll('text').length;
  diagram.dataset.size = nodes <= 7 && lines <= 12 ? 'simple'
    : nodes <= 7 && lines <= 16 ? 'compact'
    : nodes <= 10 && lines <= 25 ? 'medium' : 'wide';

  // Only trim the process_views title band. Other SVG formats and distinct
  // subfigure titles must retain their original framing.
  const normalize = value => value.trim().replace(/\s+/g, ' ');
  const title = normalize(svg.getAttribute('aria-label') || '');
  if (!title || title !== normalize(heading?.textContent || '')) return;
  const labels = [];
  let part = svg.firstElementChild?.nextElementSibling;
  while (part?.localName === 'text') {
    labels.push(part.textContent);
    part = part.nextElementSibling;
  }
  if (normalize(labels.join(' ')) !== title || part?.localName !== 'path') return;
  const rule = /^M24 (\d+)H768$/.exec(part.getAttribute('d'));
  const box = svg.viewBox.baseVal;
  if (!rule || box.y !== 0) return;
  let top = Number(rule[1]) + 2;
  // A single relationship legend can repeat the first group caption.
  // Keep the group and its border, never trim multi-key legends or summaries.
  if (svg.dataset.view === 'structure') {
    let key = part.nextElementSibling;
    while (key?.localName === 'path') key = key.nextElementSibling;
    const group = key?.nextElementSibling;
    const caption = group?.nextElementSibling;
    if (key?.localName === 'text' && group?.localName === 'rect' &&
        caption?.localName === 'text' && key.textContent === caption.textContent) {
      top = Math.max(top, Number(group.getAttribute('y')) - 4);
      if (top < box.height) key.setAttribute?.('display', 'none');
    }
  }
  if (top >= box.height) return;
  // Exclude the repeated title from PDF text extraction as well as the viewport.
  for (let label = svg.firstElementChild.nextElementSibling; label !== part; label = label.nextElementSibling)
    label.setAttribute?.('display', 'none');
  svg.setAttribute('viewBox', `${box.x} ${top} ${box.width} ${box.height - top}`);
}
