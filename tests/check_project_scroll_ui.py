"""Browserpruefung: Fester Tabellenkopf und Rueckkehr zur vorherigen Listenposition.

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
                assert all(not s['arrow'] and s['shadow'] == (s['scrollY'] > 0) for s in samples), (width, samples)

            def wheel(delta, target):
                page.mouse.wheel(0, delta)
                page.wait_for_function('y => Math.abs(scrollY - y) < 1', arg=target)
                settle()

            def row_under_header():
                return page.evaluate('''() => {
                    const bottom = document.querySelector('#aufgabenTableContainer > .table-header').getBoundingClientRect().bottom;
                    const rows = [...document.querySelectorAll('#aufgabenTableContainer > .table-body > .table-row-wrapper')];
                    const index = rows.findIndex(row => row.getBoundingClientRect().bottom > bottom);
                    const rect = rows[index].getBoundingClientRect();
                    return {index, top: rect.top - bottom, height: rect.height};
                }''')

            check_sticky_header()
            page.mouse.move(width / 2, height / 2)
            first = row_under_header()
            assert first['index'] == 0 and first['top'] >= 0, first
            # Two regular 50px rows per wheel tick. The preceding row stays half visible.
            for delta, y, index in [(100, 100, 1), (100, 200, 3), (-100, 100, 1)]:
                wheel(delta, y)
                row = row_under_header()
                assert row['index'] == index and abs(row['top'] + row['height']/2) < 1, row
            wheel(-100, 0)
            assert row_under_header() == first
            # Even after hitting the upper limit, small touchpad-like deltas
            # retain their pixel distance.
            page.mouse.wheel(0, -100)
            settle()
            wheel(7, 7)
            assert abs(row_under_header()['top'] - first['top'] + 7) < 1
            wheel(-7, 0)
            assert row_under_header() == first
            wheel(100, 100)
            wheel(900, 1000)

            # Inspect the actual CSS animations at a fixed point, independent of frame rate.
            project = page.locator('[data-row-id="25"]')
            original_top = project.bounding_box()['y']
            original_row = row_under_header()
            assert abs(original_row['top'] + original_row['height']/2) < 1, original_row

            def check_return():
                settle()
                assert page.evaluate('scrollY') == 1000
                assert row_under_header() == original_row
                assert abs(project.bounding_box()['y'] - original_top) < 1

            def sample_motion():
                return project.evaluate('''wrapper => {
                    const detail = wrapper.querySelector(':scope > .table-row-detail');
                    const bars = [document.querySelector('#filterBar'),
                        document.querySelector('#aufgabenTableContainer > .table-header')];
                    const top = () => wrapper.getBoundingClientRect().top;
                    const before = top();
                    wrapper.querySelector('.expand-icon').click();
                    const elements = [wrapper, ...bars];
                    if (wrapper.classList.contains('expanded')) elements.push(detail);
                    const animations = elements.map(el =>
                        el.getAnimations().find(animation => animation.animationName?.startsWith('project-')));
                    const durations = animations.map(animation => animation.effect.getTiming().duration);
                    for (const animation of animations) animation.pause();
                    const samples = [0, 125, 250, 375, 500].map(time => {
                        for (const animation of animations) animation.currentTime = time;
                        const rect = detail.getBoundingClientRect();
                        return {top: top(), detailOffset: rect.top - top(), detailHeight: rect.height,
                            opacity: bars.map(el => Number(getComputedStyle(el).opacity))};
                    });
                    for (const animation of animations) animation.finish();
                    return {before, durations, samples};
                }''')

            for opening in (True, False):
                motion = sample_motion()
                assert motion['durations'] == [500] * (4 if opening else 3), motion
                samples = motion['samples']
                start, end = samples[0]['top'], samples[-1]['top']
                assert abs(motion['before'] - start) < 1, motion
                assert (end < start if opening else end > start), motion
                halfway = (start + end) / 2
                positions = [start, start, start, halfway, end] if opening else [start, halfway, end, end, end]
                opacity = [1, 0.5, 0, 0, 0] if opening else [0, 0, 0, 0.5, 1]
                for sample, y, alpha in zip(samples, positions, opacity):
                    assert abs(sample['top'] - y) < 1, motion
                    assert all(abs(value - alpha) < 0.01 for value in sample['opacity']), motion
                expect(page.locator('.project-opening, .project-closing')).to_have_count(0)
                assert abs(project.bounding_box()['y'] - end) < 1, motion
                if opening:
                    assert all(abs(s['detailOffset'] - samples[0]['detailOffset']) < 1 for s in samples), motion
                    heights = [s['detailHeight'] for s in samples]
                    assert heights[0] == 0 and heights[2] > 0, heights
                    assert abs(heights[1] - heights[2] / 2) < 1, heights
                    assert heights[2] == heights[3] == heights[4], heights
                    expect(page.locator('#filterBar')).to_be_hidden()
                    assert abs(end - page.locator('.main-app > .header').bounding_box()['height'] - 4) < 1, end

            # Closing returns to the same partial row, including its wheel offset.
            check_return()
            wheel(100, 1100)
            row = row_under_header()
            assert row['index'] == original_row['index'] + 2 and row['top'] == original_row['top'], row
            wheel(-100, 1000)
            check_return()

            # An interrupted opening must restore the list immediately.
            project.evaluate('''wrapper => {
                const icon = wrapper.querySelector('.expand-icon');
                icon.click();
                icon.click();
            }''')
            expect(page.locator('.project-opening')).to_have_count(0)
            expect(page.locator('#filterBar')).to_be_visible()
            check_return()
            page.emulate_media(reduced_motion='reduce')
            setting = page.locator('#taskMotion')
            expect(setting.locator('option[value="system"]')).to_have_text('System (Aus)')
            project.evaluate("wrapper => wrapper.querySelector('.expand-icon').click()")
            expect(page.locator('.project-opening')).to_have_count(0)
            assert page.locator('#filterBar').is_hidden()
            project.locator(':scope > .table-row > .expand-icon').click()
            check_return()

            # Scrolling within the project and following another project link
            # must leave the original list position intact.
            project.locator(':scope > .table-row > .expand-icon').click()
            expect(page.locator('#subtaskContainer_25 .subtask-row')).to_have_count(len(subtasks))
            wheel(100, 100)
            page.evaluate('openLinkedProject(24)')
            page.locator('[data-row-id="24"] > .table-row > .expand-icon').click()
            check_return()
            wheel(-1000, 0)
            assert row_under_header() == first

            # Explicit opt-in overrides reduced motion for both kinds of rows and survives reload.
            page.locator('#settingsBtn').click()
            setting.select_option('on')
            page.reload()
            expect(setting).to_have_value('on')
            expect(project).to_be_visible()
            project.evaluate('el => el.scrollIntoView({block: "center"})')
            project.locator(':scope > .table-row > .expand-icon').click()
            expect(page.locator('.project-opening')).to_have_count(1)
            expect(page.locator('#filterBar')).to_be_hidden()
            expect(page.locator('#subtaskContainer_25 .subtask-row')).to_have_count(len(subtasks))
            transitions = page.evaluate('''() => {
                toggleSubTaskDetail(25, 101);
                return document.querySelector('[data-subtask-detail-id="101"] .subtask-detail-reveal')
                    .getAnimations().map(anim => anim.transitionProperty);
            }''')
            assert 'opacity' in transitions and 'grid-template-rows' in transitions, transitions
            project.locator(':scope > .table-row > .expand-icon').click()
            expect(page.locator('.project-closing')).to_have_count(0)
            page.emulate_media(reduced_motion='no-preference')
            page.locator('#settingsBtn').click()
            expect(setting.locator('option[value="system"]')).to_have_text('System (An)')
            setting.select_option('off')
            expect(page.locator('body.reduce-task-motion')).to_have_count(1)
            setting.select_option('system')
            page.locator('#settingsBtn').click()
            page.evaluate('window.scrollTo(0, 0)')

            def check_collapse(task_id):
                icon = page.locator(f'[data-row-id="{task_id}"] > .table-row > .expand-icon')
                icon.evaluate('el => el.scrollIntoView({block: "center"})')
                settle()
                original_y = page.evaluate('scrollY')
                original_icon_top = icon.bounding_box()['y']
                first_visible = row_under_header()
                icon.click()
                expect(page.locator(f'#subtaskContainer_{task_id} .subtask-row')).to_have_count(len(subtasks))
                expect(page.locator('#filterBar')).to_be_hidden()
                page.evaluate('window.scrollTo(0, 0)')
                settle()
                box = icon.bounding_box()
                # A physical click cannot auto-scroll the row after the collapse.
                page.mouse.click(box['x'] + box['width']/2, box['y'] + box['height']/2)
                expect(page.locator('.project-closing')).to_have_count(0)
                expect(page.locator('#filterBar')).to_be_visible()
                settle()
                metrics = page.evaluate('''id => {
                    const wrapper = document.querySelector(`[data-row-id="${id}"]`);
                    const row = wrapper.querySelector(':scope > .table-row').getBoundingClientRect();
                    const headers = ['.main-app > .header', '#filterBar', '#aufgabenTableContainer > .table-header']
                        .map(selector => document.querySelector(selector).getBoundingClientRect());
                    return {top: row.top, bottom: row.bottom, visibleTop: Math.max(...headers.map(rect => rect.bottom)),
                        filterHeight: headers[1].height, scrollY};
                }''', str(task_id))
                context = (width, task_id, original_y, metrics)
                assert abs(metrics['scrollY'] - original_y) < 1, context
                assert abs(icon.bounding_box()['y'] - original_icon_top) < 1, context
                assert row_under_header() == first_visible, context
                assert metrics['top'] >= metrics['visibleTop'] + 3, context
                assert metrics['bottom'] <= height, context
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
    print('Project scroll checks passed: sticky header, half-row wheel hint, fine scrolling, viewport resizing, first/middle/last rows, repeated collapse, wrapped filters, sorting, filtering and short lists at two viewport sizes.')


if __name__ == '__main__':
    main()
