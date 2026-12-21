"""Optional visual and interaction smoke test. Run after installing Playwright Chromium."""
import asyncio
import os
from unittest.mock import patch

from aiohttp.test_utils import TestServer
from playwright.async_api import async_playwright, expect
from server import create_app, tick


async def check():
    app = create_app(':memory:',interval=0)
    for outcome in ['4','2','Wd','1']:
        app['store'].tick(outcome)
    async with TestServer(app) as server, async_playwright() as runtime:
        browser = await runtime.chromium.launch()
        context = await browser.new_context(viewport={'width':390,'height':844})
        page = await context.new_page()
        page.set_default_timeout(6000)
        errors = []
        page.on('pageerror',lambda error: errors.append(str(error)))
        await page.goto(str(server.make_url('/')))
        node = page.locator
        await expect(node('#status')).to_have_text('LIVE')
        await expect(node('#teams')).to_contain_text('8/0')
        for width in [320,390,768,1024,1440]:
            await page.set_viewport_size({'width':width,'height':850})
            assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth'),width
        await node('#account').click()
        await node('#switch').click()
        await node('[name=name]').fill('Local test')
        await node('[name=email]').fill('local@example.org')
        await node('[name=password]').fill('Local-test-123')
        await node('#auth button').click()
        await expect(node('#account')).to_have_text('Local test')
        await node('[data-value="6-10"]').click()
        await node('#lock').click()
        await expect(node('#lock')).to_contain_text('locked')
        await node('#talk input').fill('Great batting!')
        await node('#talk button').click()
        await expect(node('#messages')).to_contain_text('Great batting!')
        await node('[data-tab=ask]').click()
        await node('.choices button').first.click()
        await expect(node('#answer')).to_contain_text('R. Sharma with 7 runs')
        await node('[data-tab=card]').click()
        await expect(node('#card')).to_contain_text('R. Sharma')
        await page.evaluate('navigator.serviceWorker.ready.then(() => true)')
        await context.set_offline(True)
        await page.reload()
        await expect(node('#status')).to_have_text('OFFLINE')
        await expect(node('#teams')).to_contain_text('8/0')
        await tick(app)
        await context.set_offline(False)
        await expect(node('#status')).to_have_text('LIVE')
        await node('[data-tab=feed]').click()
        await expect(node('.event')).to_have_count(5)
        assert not errors, errors
        await browser.close()
        print('Browser smoke test passed')


if __name__=='__main__':
    with patch.dict(os.environ,dict(LLM_API_KEY='',ADMIN_EMAIL='',REDIS_URL='',REPLICA='')):
        asyncio.run(check())
