"""Rebuild the reviewed public edition from its paired manuscripts and figures."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

from sdd.config import load
from sdd.export_site import export_site
from sdd.reader_projection import forward_page
from sdd.site_build import verify_site, write_manifest
from sdd.term_edition import compile_edition


def read(path):
    return json.loads(path.read_bytes())


# Each layer checks its exact input paragraphs, including both translations.
LAYERS = ('topic-edits.json', 'reader-seven.json', 'first-read.json', 'whole-book.json',
          'reader-goals.json', 'reader-prune.json')


def apply_layers(reading, output):
    script = Path(__file__).resolve().parents[1] / 'refresh_topics.py'
    for edits in LAYERS:
        target = (output / 'site' if edits == LAYERS[-1]
                  else output / 'intermediate' / Path(edits).stem)
        subprocess.run([sys.executable, script, reading, target, '--edits', edits], check=True)
        reading = target


def render(source, assets, output):
    here = Path(__file__).resolve().parent
    repo = here.parents[2]
    plan = read(here / 'projection.json')
    commit = subprocess.check_output(['git', '-C', source, 'rev-parse', 'HEAD'], text=True)
    if commit.strip() != plan['source']:
        raise ValueError('Different libcamera revision')
    archive = here / 'inputs.zip'
    if hashlib.sha256(archive.read_bytes()).hexdigest() != plan['sha256']:
        raise ValueError('Manuscript archive changed')
    output.mkdir(parents=True)
    with zipfile.ZipFile(archive) as inputs:
        inputs.extractall(output / 'inputs')
    project = output / 'inputs' / 'edited'
    (project / 'config').mkdir()
    profile = read(here / 'profile.json')
    profile['paths'].update({k: str(repo / k) for k in ('style', 'templates', 'prompts')})
    profile['source'].update(root=str(source), compile_commands=str(source / 'build/compile_commands.json'))
    profile['site'].update(mermaid_dir=str(assets), english_catalog=str(output / 'inputs' / 'catalog.json'))
    config = project / 'sdd.yaml'
    config.write_text(json.dumps(profile, ensure_ascii=False), encoding='utf8')
    cfg = load(config, require_explicit_cli=True)
    cfg.set_figure_views(read(project / 'views.json'))
    original = output / 'intermediate' / 'original'
    original.parent.mkdir()
    export_site(cfg, original, include_source_commit=False, localized_figures=read(output / 'inputs' / 'en.json'))
    site = output / 'intermediate' / 'edition'
    compile_edition(original, site, load(here.parent / 'sdd.yaml'))
    manifest = read(site / 'site-manifest.json')
    for old, (target, anchors, default) in plan['aliases'].items():
        if not old.isascii() or not old.replace('-', '').isalnum():
            raise ValueError('Invalid previous chapter ID')
        for language in ('ko', 'en'):
            path = site / ('en' if language == 'en' else '') / (old + '.html')
            with path.open('x', encoding='utf8') as f:
                f.write(forward_page(language, target + '.html', anchors, default))
            manifest['outputs'][path.relative_to(site).as_posix()] = ''
    write_manifest(site, manifest, manifest['outputs'])
    verify_site(site)
    reading = output / 'intermediate' / 'reading'
    subprocess.run([sys.executable, here.parent / 'refresh_reading_flow.py',
                    site, reading], check=True)
    apply_layers(reading, output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('source', 'assets', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    render(args.source.resolve(), args.assets.resolve(), args.output.resolve())
