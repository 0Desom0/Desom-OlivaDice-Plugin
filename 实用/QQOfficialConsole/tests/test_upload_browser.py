"""真实 WebUI 的文件草稿、串行发送及窄屏搜索；父页桥不连接 QQ。"""
import base64
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright


INDEX = Path(__file__).resolve().parents[1] / 'QQOfficialConsole' / 'webui' / 'index.html'
ORIGIN = 'http://console.test'
PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j5ioAAAAASUVORK5CYII='
)
PARENT = r'''<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
<style>html,body{margin:0;width:100%;height:100%;overflow:hidden}iframe{width:100%;height:100%;border:0;display:block}</style>
</head><body><script>
const chat = {bot_hash:'test-bot',chat_type:'qq_group',chat_id:'test-group',
    display_name:'测试群',self_role:'member',role_updated_at:4102444800,unread:0,mention_unread:0};
const message = {...chat,id:11,direction:'in',sender_id:'member',sender_name:'Sender'.repeat(30),
    chat_name:'ChatName'.repeat(30),msg_kind:'text',content_text:'LongUnbrokenBody'.repeat(30),
    content_json:{},created_at:1735689600};
window.bridge = {requests:[],sends:[],uploads:{},errors:[],active:0,maxActive:0};
function reply(source, request, payload) {
    source.postMessage({type:'olivos:plugin_reply',request_id:request.request_id,payload}, '*');
}
bridge.finishSend = (index, ok) => {
    const send = bridge.sends[index];
    if (!send || send.done) throw Error('Send is missing or already completed');
    send.done = true;
    bridge.active--;
    reply(send.source, send.request, ok
        ? {ok:true,local_id:100+index,message_id:'sent-'+index,keyword:'成功',images:[],files:[]}
        : {ok:false,keyword:'测试发送失败'});
};
window.addEventListener('message', e => {
    const d = e.data;
    if (!d || d.type !== 'olivos:plugin_event') return;
    const action = d.event.replace(/^QQOfficialConsole_/, '');
    const p = d.payload;
    bridge.requests.push({action,payload:p});
    let result = {ok:true};
    switch (action) {
        case 'Bootstrap': result = {...result,bots:[{hash:'test-bot',name:'测试机器人'}],
            settings:{last_bot_hash:'test-bot',poll_interval_ms:60000,show_help:false}}; break;
        case 'ListChats': result.chats = [chat]; break;
        case 'BotSelf': result.name = '测试机器人'; break;
        case 'UnreadState': result = {...result,unread:0,mention_unread:0}; break;
        case 'ListMembers': result.members = []; break;
        case 'PullMessages': result = {...result,messages:[],changes:[],change_cursor:0}; break;
        case 'CacheGet': result.found = false; break;
        case 'ChatAction': result.chat = chat; break;
        case 'PassiveStatus': result.token = null; break;
        case 'CachePut': case 'UploadAbort': break;
        case 'SearchGlobal': result = {...result,chats:[chat],messages:[message]}; break;
        case 'SearchChat': result.messages = [message]; break;
        case 'UploadBegin': {
            const id = 'upload-'+Object.keys(bridge.uploads).length;
            bridge.uploads[id] = {...p,chunks:[],bytes:0};
            result.upload_id = id;
            break;
        }
        case 'UploadChunk': {
            const upload = bridge.uploads[p.upload_id];
            if (!upload || p.index !== upload.chunks.length) {
                bridge.errors.push('Invalid upload chunk order');
                result = {ok:false,keyword:'Invalid chunk'};
                break;
            }
            upload.chunks.push(p.data_b64);
            upload.bytes += atob(p.data_b64).length;
            break;
        }
        case 'Send': {
            const items = p.files || p.images || [];
            const names = items.map(item => {
                const upload = bridge.uploads[item.upload_id];
                if (!upload || upload.bytes !== upload.size) bridge.errors.push('Send before upload completed');
                return upload?.name;
            });
            bridge.active++;
            bridge.maxActive = Math.max(bridge.maxActive, bridge.active);
            bridge.sends.push({request:d,source:e.source,names,done:false});
            return; // 每次发送都由测试释放响应，不能凭瞬时计数误判串行。
        }
        default:
            bridge.errors.push('Unexpected API: '+action);
            result = {ok:false,keyword:'Unexpected API: '+action};
    }
    reply(e.source, d, result);
});
</script><iframe id="plugin" src="/index.html"></iframe></body></html>'''


def file_payload(name, image=False):
    return {'name': name, 'mimeType': 'image/png' if image else 'text/plain',
            'buffer': PNG if image else b'local browser regression\n'}


class ConsolePage:
    def __init__(self, page):
        self.page = page
        self.frame = page.frame_locator('#plugin')

    def requests(self, action):
        return self.page.evaluate(
            'action => bridge.requests.filter(r => r.action === action).map(r => r.payload)', action,
        )

    def sends(self):
        return self.page.evaluate(
            '() => bridge.sends.map(s => ({payload:s.request.payload,names:s.names,done:s.done}))',
        )

    def wait_sends(self, count):
        self.page.wait_for_function('n => bridge.sends.length >= n', arg=count)
        assert len(self.sends()) == count

    def finish_send(self, index, ok=True):
        self.page.evaluate('([index, ok]) => bridge.finishSend(index, ok)', [index, ok])

    def idle(self):
        expect(self.frame.locator('#send')).to_be_enabled()

    def choose(self, button, files):
        with self.page.expect_file_chooser() as chooser:
            self.frame.locator(button).click()
        chooser.value.set_files(files)
        self.idle()

    def drop(self, selector, files):
        # 仅合成浏览器 File / DataTransfer 事件，不读写插件 state 或调用内部函数。
        self.frame.locator(selector).evaluate('''(zone, files) => {
            const transfer = new DataTransfer();
            for (const file of files) transfer.items.add(new File(
                [Uint8Array.from(atob(file.data), c => c.charCodeAt(0))], file.name,
                {type:file.mimeType}));
            zone.dispatchEvent(new DragEvent('dragover', {bubbles:true,cancelable:true,dataTransfer:transfer}));
            zone.dispatchEvent(new DragEvent('drop', {bubbles:true,cancelable:true,dataTransfer:transfer}));
        }''', [{'name': f['name'], 'mimeType': f['mimeType'],
               'data': base64.b64encode(f['buffer']).decode('ascii')} for f in files])

    def assert_serial(self):
        assert self.page.evaluate('bridge.maxActive') == 1
        assert self.page.evaluate('bridge.active') == 0


@pytest.fixture(scope='module')
def edge():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        yield browser
        browser.close()


@pytest.fixture
def console_page(edge):
    context = edge.new_context(viewport={'width': 1200, 'height': 800})
    page = context.new_page()
    page.set_default_timeout(5000)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))

    def route_request(route):
        if route.request.url == ORIGIN + '/':
            route.fulfill(body=PARENT, content_type='text/html; charset=utf-8')
        elif route.request.url == ORIGIN + '/index.html':
            route.fulfill(body=INDEX.read_text(encoding='utf-8'), content_type='text/html; charset=utf-8')
        else:
            errors.append('Unexpected network request: ' + route.request.url)
            route.abort()

    context.route('**/*', route_request)
    try:
        page.goto(ORIGIN + '/')
        console = ConsolePage(page)
        console.frame.locator('#chats .chat-item').click()
        expect(console.frame.locator('#chatTitle')).to_have_text('测试群')
        # PassiveStatus 只在会话加载完成、switching 已结束后请求。
        expect(console.frame.locator('#status')).to_have_text('QQ 群消息')
        yield console
    finally:
        bridge_errors = page.evaluate('window.bridge?.errors || []') if not page.is_closed() else []
        context.close()
        assert not errors, '\n'.join(errors)
        assert not bridge_errors, '\n'.join(bridge_errors)


def test_lower_drop_only_adds_images_and_file_to_draft(console_page):
    ui = console_page
    files = [file_payload('first.png', True), file_payload('second.png', True), file_payload('notes.txt')]
    ui.drop('#composer', files)
    expect(ui.frame.locator('#editor .edit-image')).to_have_count(2)
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(1)
    expect(ui.frame.locator('#attachments')).to_contain_text('notes.txt')
    ui.idle()
    assert [(p['name'], p['kind']) for p in ui.requests('UploadBegin')] == [
        ('first.png', 'image'), ('second.png', 'image'), ('notes.txt', 'file'),
    ]
    chunks = ui.requests('UploadChunk')
    assert [base64.b64decode(p['data_b64']) for p in chunks] == [f['buffer'] for f in files]
    assert ui.sends() == []
    expect(ui.frame.locator('#overlay')).to_be_hidden()


def test_upper_drop_confirms_serial_files_and_retains_only_failure(console_page):
    ui = console_page
    files = [file_payload('first.png', True), file_payload('retry.txt'), file_payload('last.txt')]
    ui.drop('.message-pane', files)
    expect(ui.frame.locator('#dialogTitle')).to_have_text('确认发送文件')
    expect(ui.frame.locator('#dialogBody .result')).to_have_count(3)
    for f in files:
        expect(ui.frame.locator('#dialogBody')).to_contain_text(f['name'])
    assert ui.sends() == []
    assert ui.requests('UploadBegin') == []
    ui.frame.get_by_role('button', name='取消', exact=True).click()
    expect(ui.frame.locator('#overlay')).to_be_hidden()
    assert ui.sends() == []
    assert ui.requests('UploadBegin') == []
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(0)

    ui.drop('.message-pane', files)
    expect(ui.frame.locator('#dialogTitle')).to_have_text('确认发送文件')
    assert ui.sends() == []
    ui.frame.get_by_role('button', name='确认逐个发送', exact=True).click()
    ui.wait_sends(1)
    expect(ui.frame.locator('#send')).to_be_disabled()
    assert [p['name'] for p in ui.requests('UploadBegin')] == ['first.png']
    ui.finish_send(0)
    ui.wait_sends(2)
    ui.finish_send(1, ok=False)
    ui.wait_sends(3)
    ui.finish_send(2)
    ui.idle()
    assert [s['names'] for s in ui.sends()] == [['first.png'], ['retry.txt'], ['last.txt']]
    assert all(s['payload']['kind'] == 'file' and len(s['payload']['files']) == 1 for s in ui.sends())
    assert all(p['kind'] == 'file' for p in ui.requests('UploadBegin'))
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(1)
    expect(ui.frame.locator('#attachments')).to_contain_text('retry.txt')
    expect(ui.frame.locator('#attachments')).not_to_contain_text('first.png')
    expect(ui.frame.locator('#attachments')).not_to_contain_text('last.txt')
    expect(ui.frame.locator('#notice')).to_contain_text('未完成项已留在输入框')

    ui.frame.locator('#send').click()
    ui.wait_sends(4)
    assert ui.sends()[3]['names'] == ['retry.txt']
    assert [p['name'] for p in ui.requests('UploadBegin')] == ['first.png', 'retry.txt', 'last.txt', 'retry.txt']
    ui.finish_send(3)
    ui.idle()
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(0)
    assert len(ui.sends()) == 4
    ui.assert_serial()


def test_file_button_keeps_images_as_files_until_send(console_page):
    ui = console_page
    ui.choose('#uploadFile', [file_payload('original.png', True), file_payload('readme.txt')])
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(2)
    expect(ui.frame.locator('#editor .edit-image')).to_have_count(0)
    assert [p['kind'] for p in ui.requests('UploadBegin')] == ['file', 'file']
    assert ui.sends() == []
    ui.frame.locator('#send').click()
    ui.wait_sends(1)
    ui.finish_send(0)
    ui.wait_sends(2)
    ui.finish_send(1)
    ui.idle()
    assert [s['names'] for s in ui.sends()] == [['original.png'], ['readme.txt']]
    assert all(s['payload']['kind'] == 'file' for s in ui.sends())
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(0)
    ui.assert_serial()


def test_text_images_are_sent_one_per_request(console_page):
    ui = console_page
    ui.frame.locator('#kind').select_option('text')
    ui.choose('#image', [file_payload(f'image-{n}.png', True) for n in range(3)])
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(3)
    assert ui.sends() == []
    ui.frame.locator('#send').click()
    for n in range(3):
        ui.wait_sends(n + 1)
        expect(ui.frame.locator('#send')).to_be_disabled()
        send = ui.sends()[n]
        assert send['names'] == [f'image-{n}.png']
        assert send['payload']['kind'] == 'text'
        assert len(send['payload']['images']) == 1
        assert not send['payload'].get('files')
        ui.finish_send(n)
    ui.idle()
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(0)
    assert len(ui.sends()) == 3
    ui.assert_serial()


def test_mixed_markdown_and_file_retry_does_not_resend_successful_message(console_page):
    ui = console_page
    ui.frame.locator('#editor').fill('混合草稿正文')
    ui.choose('#image', [file_payload('inline.png', True)])
    ui.choose('#uploadFile', [file_payload('retry-file.txt')])
    expect(ui.frame.locator('#editor .edit-image')).to_have_count(1)
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(1)
    marker = ui.frame.locator('#editor .edit-image').get_attribute('data-marker')
    assert marker
    assert ui.sends() == []
    assert [p['kind'] for p in ui.requests('UploadBegin')] == ['image', 'file']

    ui.frame.locator('#send').click()
    ui.wait_sends(1)
    first = ui.sends()[0]
    assert first['names'] == ['inline.png']
    assert first['payload']['kind'] == 'markdown'
    assert '混合草稿正文' in first['payload']['markdown']
    assert '{{' + marker + '}}' in first['payload']['markdown']
    assert len(first['payload']['images']) == 1
    assert first['payload']['images'][0]['marker'] == marker
    assert not first['payload'].get('files')
    expect(ui.frame.locator('#send')).to_be_disabled()

    ui.finish_send(0)
    ui.wait_sends(2)
    second = ui.sends()[1]
    assert second['names'] == ['retry-file.txt']
    assert second['payload']['kind'] == 'file'
    assert len(second['payload']['files']) == 1
    assert not second['payload'].get('images')
    expect(ui.frame.locator('#editor')).to_have_text('')
    expect(ui.frame.locator('#editor .edit-image')).to_have_count(0)
    ui.finish_send(1, ok=False)
    ui.idle()
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(1)
    expect(ui.frame.locator('#attachments')).to_contain_text('retry-file.txt')
    expect(ui.frame.locator('#attachments')).not_to_contain_text('inline.png')

    ui.frame.locator('#send').click()
    ui.wait_sends(3)
    retry = ui.sends()[2]
    assert retry['names'] == ['retry-file.txt']
    assert retry['payload']['kind'] == 'file'
    assert len(retry['payload']['files']) == 1
    assert not retry['payload'].get('images')
    assert [p['name'] for p in ui.requests('UploadBegin')] == ['inline.png', 'retry-file.txt', 'retry-file.txt']
    ui.finish_send(2)
    ui.idle()
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(0)
    expect(ui.frame.locator('#editor')).to_have_text('')
    assert [s['payload']['kind'] for s in ui.sends()] == ['markdown', 'file', 'file']
    ui.assert_serial()


def test_text_first_image_failure_keeps_only_failed_image_and_continues_batch(console_page):
    ui = console_page
    ui.frame.locator('#kind').select_option('text')
    ui.choose('#image', [file_payload(f'image-{n}.png', True) for n in range(3)])
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(3)
    assert ui.sends() == []
    ui.frame.locator('#send').click()
    for n in range(3):
        ui.wait_sends(n + 1)
        send = ui.sends()[n]
        assert send['names'] == [f'image-{n}.png']
        assert send['payload']['kind'] == 'text'
        assert len(send['payload']['images']) == 1
        assert not send['payload'].get('files')
        expect(ui.frame.locator('#send')).to_be_disabled()
        ui.finish_send(n, ok=n != 0)
    ui.idle()
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(1)
    expect(ui.frame.locator('#attachments')).to_contain_text('image-0.png')
    expect(ui.frame.locator('#attachments')).not_to_contain_text('image-1.png')
    expect(ui.frame.locator('#attachments')).not_to_contain_text('image-2.png')
    assert len(ui.sends()) == 3

    ui.frame.locator('#send').click()
    ui.wait_sends(4)
    retry = ui.sends()[3]
    assert retry['names'] == ['image-0.png']
    assert retry['payload']['kind'] == 'text'
    assert len(retry['payload']['images']) == 1
    assert [p['name'] for p in ui.requests('UploadBegin')] == [
        'image-0.png', 'image-1.png', 'image-2.png', 'image-0.png',
    ]
    ui.finish_send(3)
    ui.idle()
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(0)
    assert len(ui.sends()) == 4
    ui.assert_serial()


def assert_no_horizontal_overflow(ui, selector):
    failures = ui.frame.locator(selector).evaluate('''root => {
        const failures = [];
        const viewport = document.documentElement.clientWidth;
        for (const node of [document.documentElement, root, ...root.querySelectorAll(
            '.search-form,.search-results,.result,.search-msg-head,input,label,.segmented,.segmented button')]) {
            const rect = node.getBoundingClientRect();
            if (!rect.width || !rect.height) continue;
            if (rect.left < -1 || rect.right > viewport + 1 || node.scrollWidth > node.clientWidth + 1)
                failures.push({tag:node.tagName,class:node.className,type:node.type,
                    left:rect.left,right:rect.right,width:node.clientWidth,scroll:node.scrollWidth});
        }
        return failures;
    }''')
    assert failures == [], failures


@pytest.mark.parametrize('width', [320, 390])
def test_mobile_search_long_body_dates_and_filters_fit(console_page, width):
    ui = console_page
    ui.page.set_viewport_size({'width': width, 'height': 844})
    ui.frame.locator('#showChats').click()
    ui.frame.locator('#globalOpen').click()
    expect(ui.frame.locator('#dialogBody .search-msg')).to_have_count(1)
    expect(ui.frame.locator('#dialogBody .search-msg')).to_contain_text('LongUnbrokenBody')
    ui.frame.locator('#dialogBody input[type=search]').fill('LongUnbrokenBody')
    ui.frame.locator('#dialogBody input[type=search]').press('Enter')
    expect(ui.frame.locator('#dialogBody .search-loading')).to_be_hidden()
    assert_no_horizontal_overflow(ui, '#dialogBody')
    for scope in ['message', 'group', 'private', 'all']:
        ui.frame.locator(f'#dialogBody .segmented button[data-value="{scope}"]').click()
        assert_no_horizontal_overflow(ui, '#dialogBody')
    ui.frame.locator('#dialogClose').click()
    ui.frame.locator('#chats .chat-item').click()
    ui.frame.locator('#history').click()
    expect(ui.frame.locator('#rightBody [data-record]')).to_have_count(1)
    expect(ui.frame.locator('#rightBody [data-record]')).to_contain_text('LongUnbrokenBody')
    dates = ui.frame.locator('#rightBody input[type=date]')
    dates.nth(0).fill('2025-01-01')
    dates.nth(1).fill('2025-01-31')
    ui.frame.locator('#rightBody input[type=checkbox]').nth(0).check()
    ui.frame.get_by_role('button', name='搜索', exact=True).click()
    expect(ui.frame.locator('#rightBody .search-loading')).to_be_hidden()
    expect(ui.frame.locator('#rightBody [data-record]')).to_have_count(1)
    assert_no_horizontal_overflow(ui, '#rightBody')
    request = ui.requests('SearchChat')[-1]
    assert request['start_at'] is not None and request['end_at'] > request['start_at']
    assert request['only_self'] is True
