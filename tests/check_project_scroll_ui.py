"""Browserpruefung: Fester Tabellenkopf und sichtbare Projektzeilen beim Zuklappen.

Nutzt lokale Assets, gemockte APIs und die optionale Playwright-Installation.
"""

import asyncio
import json
import mimetypes
import sys
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dashboard.api_tasks import get_tasks_config


def main():
    config = asyncio.run(get_tasks_config())
    projects = [dict(id=i, name=f'Projekt {i:02d}', task_type='projekt', created_by=1,
                     assigned_to=None, description='Projektbeschreibung', description_format='markdown',
                     status='offen', priority=50, deadline='', can_edit_status=True, _category='mcp')
                for i in range(1, 51)]
    subtasks = [dict(id=100+i, name=f'Teilaufgabe {i}', position_number=i,
                    description='', status_percent=0, priority=50, deadline='', predecessor_ids=[])
               for i in range(1, 16)]

    def serve(route):
        path = urlparse(route.request.url).path
        if route.request.resource_type == 'document':
            route.fulfill(content_type='text/html', body=(ROOT / 'dashboard/templates/index.html').read_text())
            return
        if path.startswith('/static/'):
            file = ROOT / 'dashboard' / path.lstrip('/')
            route.fulfill(content_type=mimetypes.guess_type(file)[0] or 'application/octet-stream', body=file.read_bytes())
            return
        data = {'items': []}
        if path == '/api/tasks/config':
            data = config
        elif path == '/api/tasks':
            data = {'items': projects}
        elif path == '/api/auth/me':
            data = {'user': {'id': 1, 'is_admin': True, 'username': 'test'}}
        elif path == '/api/nextcloud/status':
            data = {'configured': False}
        elif path.startswith('/api/tasks/') and path.endswith('/subtasks'):
            project_id = int(path.split('/')[3])
            data = {'items': [{**subtask, 'project_id': project_id} for subtask in subtasks]}
        route.fulfill(content_type='application/json', body=json.dumps(data))

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width, height in ((1440, 900), (640, 700)):
            page = browser.new_page(viewport={'width': width, 'height': height})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.route('http://tareas.test/**', serve)
            page.goto('http://tareas.test/aufgaben')
            expect(page.locator('.table-row-wrapper')).to_have_count(len(projects))

            def settle():
                page.evaluate('''() => new Promise(resolve => requestAnimationFrame(() =>
                    requestAnimationFrame(() => requestAnimationFrame(resolve))))''')

            def check_sticky_header():
                samples = []
                for scroll_y in (0, 5, 15, 60, 400, 100000, 15, 5, 0):
                    page.evaluate('y => window.scrollTo({top: y, behavior: "instant"})', scroll_y)
                    settle()
                    samples.append(page.evaluate('''() => {
                        const header = document.querySelector('#aufgabenTableContainer > .table-header');
                        const filter = document.getElementById('filterBar').getBoundingClientRect();
                        const arrow = getComputedStyle(header.querySelector('.header-expand'), '::before');
                        return {top: header.getBoundingClientRect().top, filterBottom: filter.bottom, scrollY,
                            arrow: arrow.content !== 'none', shadow: getComputedStyle(header).boxShadow !== 'none'};
                    }'''))
                assert max(sample['scrollY'] for sample in samples) > 400, (width, samples)
                assert max(sample['top'] for sample in samples) - min(sample['top'] for sample in samples) < 1, (width, samples)
                assert all(abs(sample['top'] - sample['filterBottom']) < 1 for sample in samples), (width, samples)
                assert all(s['arrow'] == s['shadow'] == (s['scrollY'] > 0) for s in samples), (width, samples)

            check_sticky_header()

            # Inspect the actual CSS animations at a fixed point, independent of frame rate.
            project = page.locator('[data-row-id="25"]')
            project.evaluate('el => el.scrollIntoView({block: "center"})')
            settle()
            motion = project.evaluate('''wrapper => {
                const bars = [document.querySelector('#filterBar'),
                    document.querySelector('#aufgabenTableContainer > .table-header')];
                const top = () => wrapper.getBoundingClientRect().top;
                const before = top();
                wrapper.querySelector('.expand-icon').click();
                const animations = [wrapper, ...bars].map(el =>
                    el.getAnimations().find(animation => animation.animationName?.startsWith('project-')));
                const durations = animations.map(animation => animation.effect.getTiming().duration);
                for (const animation of animations) {
                    animation.pause();
                    animation.currentTime = 0;
                }
                const start = top();
                for (const animation of animations) animation.currentTime = 125;
                const middle = top();
                const opacity = bars.map(el => Number(getComputedStyle(el).opacity));
                for (const animation of animations) animation.play();
                return {before, start, middle, opacity, durations};
            }''')
            assert motion['durations'] == [250, 250, 250], motion
            assert abs(motion['before'] - motion['start']) < 1, motion
            assert all(abs(value - 0.5) < 0.01 for value in motion['opacity']), motion
            expect(page.locator('#filterBar')).to_be_hidden()
            end = project.bounding_box()['y']
            assert abs(end - page.locator('.main-app > .header').bounding_box()['height'] - 4) < 1, end
            assert abs(motion['middle'] - (motion['before'] + end) / 2) < 1, motion
            project.locator(':scope > .table-row > .expand-icon').click()

            # An interrupted opening must restore the list immediately.
            project.evaluate('''wrapper => {
                const icon = wrapper.querySelector('.expand-icon');
                icon.click();
                icon.click();
            }''')
            expect(page.locator('.project-opening')).to_have_count(0)
            expect(page.locator('#filterBar')).to_be_visible()
            page.emulate_media(reduced_motion='reduce')
            project.evaluate("wrapper => wrapper.querySelector('.expand-icon').click()")
            expect(page.locator('.project-opening')).to_have_count(0)
            assert page.locator('#filterBar').is_hidden()
            project.locator(':scope > .table-row > .expand-icon').click()
            page.emulate_media(reduced_motion='no-preference')
            page.evaluate('window.scrollTo(0, 0)')

            def check_collapse(task_id):
                icon = page.locator(f'[data-row-id="{task_id}"] > .table-row > .expand-icon')
                icon.click()
                expect(page.locator(f'#subtaskContainer_{task_id} .subtask-row')).to_have_count(len(subtasks))
                expect(page.locator('#filterBar')).to_be_hidden()
                page.evaluate('window.scrollTo(0, 0)')
                settle()
                box = icon.bounding_box()
                # A physical click cannot auto-scroll the row after the collapse.
                page.mouse.click(box['x'] + box['width']/2, box['y'] + box['height']/2)
                expect(page.locator('#filterBar')).to_be_visible()
                settle()
                metrics = page.evaluate('''id => {
                    const wrapper = document.querySelector(`[data-row-id="${id}"]`);
                    const row = wrapper.querySelector(':scope > .table-row').getBoundingClientRect();
                    const headers = ['.main-app > .header', '#filterBar', '#aufgabenTableContainer > .table-header']
                        .map(selector => document.querySelector(selector).getBoundingClientRect());
                    return {top: row.top, bottom: row.bottom, visibleTop: Math.max(...headers.map(rect => rect.bottom)),
                        filterHeight: headers[1].height, scrollY, maxScroll: document.documentElement.scrollHeight - innerHeight};
                }''', str(task_id))
                context = (width, task_id, metrics)
                assert metrics['top'] >= metrics['visibleTop'] + 3, context
                assert metrics['bottom'] <= height, context
                if metrics['scrollY'] < metrics['maxScroll'] - 1:
                    assert metrics['top'] <= metrics['visibleTop'] + 6, context
                return metrics

            # Top, middle and last project, including repeated return from the focused view.
            for task_id in (50, 25, 1):
                for _ in range(2):
                    metrics = check_collapse(task_id)
            if width == 640:
                assert metrics['filterHeight'] > 51, metrics  # Wrapped filters need a larger offset.

            # Sorting and filtering still apply when the full list returns.
            page.evaluate("() => { aufgabenTable.setFilter('typeFilter', 'projekt'); aufgabenTable.sortBy('id'); }")
            check_collapse(25)
            assert page.locator('.table-row-wrapper').evaluate_all('(rows) => rows.map(row => Number(row.dataset.rowId))') == list(range(1, 51))
            assert page.evaluate("aufgabenTable.filterValues.typeFilter") == 'projekt'
            check_sticky_header()

            # Re-measure wrapped filters when the viewport changes while scrolled down.
            page.evaluate('window.scrollTo(0, 400)')
            page.set_viewport_size({'width': 640 if width == 1440 else 1440, 'height': height})
            check_sticky_header()
            page.set_viewport_size({'width': width, 'height': height})

            # At a short list's natural end the browser keeps the whole project row visible.
            page.evaluate("applySearchFilter('Projekt 25')")
            expect(page.locator('.table-row-wrapper')).to_have_count(1)
            check_collapse(25)
            assert errors == [], errors
            page.close()
        browser.close()
    print('Project scroll checks passed: stationary header from the first scroll step, viewport resizing, first/middle/last rows, repeated collapse, wrapped filters, sorting, filtering and short lists at two viewport sizes.')


if __name__ == '__main__':
    main()
