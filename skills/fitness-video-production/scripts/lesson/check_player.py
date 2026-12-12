"""Browser smoke test of one exported three-chapter lesson."""
from pathlib import Path
import json,sys,tempfile,time
from playwright.sync_api import sync_playwright
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lesson import browser_context

def smoke(html):
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        b=browser_context(pw)
        page=b.new_page(viewport={"width":1340,"height":920})
        page.set_default_timeout(8000)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(html.resolve().as_uri())
        page.wait_for_function('window.lessonReady === true')
        val=page.evaluate
        def wait(expr):
            until=time.monotonic()+8
            while time.monotonic()<until:
                if val(expr):
                    return
                page.wait_for_timeout(40)
            raise AssertionError((expr, val('[current,v.currentTime,v.paused,v.seeking]'), errors))
        def goto(f):
            val('f=>go(f)',f)
            wait('!v.seeking && current==='+str(f))
        def loc():
            return val('''() => {
                const [x,y]=position(eventAt(current),current),p=project(current,layout),r=cv.getBoundingClientRect();
                return [r.x+(x-p.x)*p.scale*r.width/cv.width, r.y+((y-p.y)*p.scale+p.top)*r.height/cv.height]
            }''')
        goto(24)
        page.mouse.click(*loc())
        assert page.is_visible('#hint') and val('v.paused')
        page.click('#hint')
        page.click('#marks')
        assert not val('marks')
        page.click('#marks')
        page.click('#aspect')
        assert val("layout==='tall' && cv.width===720 && current===24")
        page.click('#next')
        wait("current===25&&!v.seeking")
        page.click('#back')
        wait("current===24&&!v.seeking")
        page.click('summary')
        page.click('#edit')
        before=val('position(selected(),current)')
        x,y=loc()
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x+14,y+4,steps=4)
        page.mouse.up()
        after=val('position(selected(),current)')
        assert after[0]>before[0]
        with page.expect_download() as dl:
            page.click('#save')
        out=Path(tmp)/'marks.json'
        dl.value.save_as(out)
        page.click('#undo')
        assert val('position(selected(),current)')==before
        page.set_input_files('#load',out)
        wait("document.getElementById('message').textContent.includes('载入更新')")
        assert val('position(selected(),current)')==after
        page.click('#edit')
        page.locator('#chapters button').nth(1).click()
        wait('current>=56&&current<158&&!v.seeking')
        page.mouse.click(*loc())
        assert page.is_visible('#hint')
        page.click('#hint')
        page.click('#slow')
        wait("!v.paused && current>59 && v.playbackRate===.5")
        page.click('#play')
        goto(220)
        assert val('hidden(eventAt(current),current)')
        goto(24)
        page.click('#repeat')
        wait('current>30 && current<55')
        wait('current>=6 && current<20')
        page.click('#play')
        page.set_viewport_size({"width":390,"height":844})
        assert val('document.documentElement.scrollWidth<=innerWidth')
        assert not errors,errors
        b.close()
        return dict(hotspot=True,seek=True,layout=True,hidden=True,edit=True,undo=True,
                    json_roundtrip=True,slow_play=True,loop=True,mobile_width=True,errors=errors)

if __name__=='__main__':
    print(json.dumps(smoke(Path(sys.argv[1]))))
