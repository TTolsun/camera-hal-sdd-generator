"""Refresh a verified public reader release without regenerating technical facts."""
from pathlib import Path
import argparse
import json
import re
import shutil

from sdd import reading_flow
from sdd.site_build import MANIFEST, digest, verify_site, write_manifest


def clean_download(text):
    # The legacy print conversion discarded the class but retained the exact summary.
    return re.sub(r'^<details open>\n<summary>(?:이 문서의 용어|Terms in this document): [^\n]+</summary>\n'
                  r'(?:(?!<details\b).)*?^</details>\n\n', '', text, flags=re.M | re.S)


def edit_repetitions(text):
    # Remove repeated conclusions only where the first explanation remains.
    if '장치 종류에 따라 달라지는 처리는 파이프라인 핸들러가 맡습니다.' in text:
        text = text.replace('카메라 목록을 관리하고 장치 종류별 처리를 파이프라인 핸들러에 맡깁니다.', '카메라 목록을 관리합니다.')
        if '부족한 부분을 확장하면 됩니다.' in text:
            text = text.replace('맞는 핸들러나 센서 지원이 없으면 해당 부분의 확장을 검토해야 합니다. 첫 완료 줄은', '첫 완료 줄은')
    if 'A Pipeline Handler handles device-specific processing.' in text:
        text = text.replace(' and delegates device-specific handling to Pipeline Handlers. First check', '. First check')
        if 'then extend whatever is missing.' in text:
            text = text.replace('If there is no suitable Handler or Sensor support, consider extending that part. The first completion', 'The first completion')
    for token in ('`CameraManager`', '<span class="code-unit"><code>CameraManager</code>가</span>'):
        suffix = '가' if token.startswith('`') else ''
        text = text.replace('목록은 비어 있을 수 있습니다. ' + token + suffix +
                            ' 시작됐다고 해서 카메라가 발견되어 등록됐거나 등록된 카메라를 사용할 수 있다는 뜻은 아닙니다.',
                            '목록은 비어 있을 수 있습니다. 목록에 카메라가 있어도 앱이 사용권을 얻을 수 있는지는 별도로 확인해야 합니다.')
    for token in ('`CameraManager`', '<code>CameraManager</code>'):
        text = text.replace('still find the camera list empty. The fact that ' + token +
                            ' has started does not mean that a camera has been discovered and registered or that a registered camera is available for use.',
                            'still find the camera list empty. Even when a camera is listed, the app must check whether it can acquire it.')
    # Exact prose only. Keep the figure explanation, the table headers and every row.
    for line in (
        '따라서 만료 처리와 상태 확정은 서로 다른 시점일 수 있습니다.',
        'Therefore, expiry handling and finalization of the status can happen at different times.',
        '아래 표는 실패 지점, 그때 UVC에 남는 상태, 확인할 책임을 차례로 보여 줍니다.',
        'The table below shows, in order, the failure point, the state left in UVC at that time, and the responsibility to check.',
        '아래 표는 왼쪽 열의 항목별로 타이머가 동작하는 방식을 보여 줍니다.',
        'The table below shows how the timer behaves for each item in the left column.',
        '세 동작은 서로 다릅니다. 아래 표는 각 동작이 뜻하는 범위를 보여 줍니다.',
        'The three operations are different from one another. The table below shows the scope of what each operation means.',
        '아래 표는 각 값이 무엇을 세는지와 가정한 제품에서의 예를 보여 줍니다.',
        'The table below shows what each value counts, with examples from an assumed product.',
    ):
        text = text.replace('<p>' + line + '</p>\n', '').replace('\n' + line + '\n\n', '\n')
    if '첫 사용에서 실패하면 잠금을 풀고, 이미 사용 중이면 기존 잠금을 유지합니다.' in text:
        text = text.replace('늘어나지 않습니다. 첫 사용에서 실패하면 잠금을 풀고, 이미 사용 중이면 잠금을 유지합니다.', '늘어나지 않습니다.')
    if 'If it fails on first use, the locks are released' in text:
        text = text.replace('is not incremented. If it fails on first use, the lock is released. If already in use, the lock is kept.', 'is not incremented.')
    return text


def refresh_css(current, template):
    # A full render appends the selected theme after the reading-flow block.
    start, end = '/* Reading flow */', '/* End reading flow */'
    before, found, rest = current.partition(start)
    if found:
        _, tail = rest.split(end, 1)
        before += tail.removeprefix('\n')
    block = template.split(start, 1)[1].split(end, 1)[0]
    return before.rstrip() + '\n\n' + start + block + end + '\n'


def build(source, out):
    verify_site(source)
    manifest = json.loads((source / MANIFEST).read_bytes())
    if out.resolve().is_relative_to(source.resolve()) or out.exists():
        raise ValueError('Use a new sibling directory')
    shutil.copytree(source, out)
    assets = Path(reading_flow.__file__).parent / 'site_assets'
    css, js = out / 'assets/reading.css', out / 'assets/site.js'
    css.write_bytes(refresh_css(css.read_text('utf8'), (assets / css.name).read_text('utf8')).encode())
    shutil.copyfile(assets / js.name, js)
    for name in manifest['outputs']:
        path = out / name
        if path.suffix not in {'.html', '.md'}:
            continue
        original = path.read_text('utf8')
        text = edit_repetitions(original)
        if path.suffix == '.html':
            text = reading_flow.section_links(text)
            if 'download' not in Path(name).parts:
                text = reading_flow.reading_layout(text, guide=path.name == 'index.html')
            for asset in (css, js):
                key = 'assets/' + asset.name
                text = text.replace(key + '?v=' + manifest['outputs'][key][:10], key + '?v=' + digest(asset)[:10])
        else:
            if 'download' in Path(name).parts:
                text = clean_download(text)
            titles = {k: v for k, v in re.findall(r'^##+ <a id="([^"]+)"></a>(.+)$', text, re.M)}
            titles.update({k: v for v, k in re.findall(r'^##+ (.+?) \{#([^}]+)\}$', text, re.M)})
            text = re.sub(r'\[(해당 절부터 읽기|Start with the relevant section)\]\(#([^)]+)\)',
                          lambda m: f'[{titles.get(m[2], m[1])}](#{m[2]})', text)
        if text != original:
            path.write_bytes(text.encode())
    manifest['inputs']['reading_flow'] = dict(parent=manifest['build_id'], layout=digest(Path(reading_flow.__file__)),
                                              edition=digest(Path(__file__)))
    order = list(manifest['outputs'])
    write_manifest(out, manifest, order)
    manifest['outputs'] = {k: manifest['outputs'][k] for k in order}
    (out / MANIFEST).write_bytes((json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode())
    print(verify_site(out))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    build(args.source, args.out)
