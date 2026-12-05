"""真实 WebUI 的文件草稿、表情库及窄屏布局；父页桥只保存测试内存数据，不连接 QQ。"""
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
const stickerPng = '__STICKER_PNG__';
const stickerMeta = ({id,name,scope}) => ({id,name,scope});
window.bridge = {requests:[],sends:[],uploads:{},errors:[],active:0,maxActive:0,nextSticker:0,
    stickers:{bot:Array.from({length:15}, (_, index) => ({
        id:'bot-'+String(index+1).padStart(2,'0'), name:'机器人表情'+String(index+1).padStart(2,'0'),
        scope:'bot',mime:'image/png',data_b64:stickerPng,
    })),global:[{id:'global-01',name:'全局表情',scope:'global',mime:'image/png',data_b64:stickerPng}]}};
function stickerReply(action, p) {
    const records = bridge.stickers[p.scope];
    const fail = keyword => {
        bridge.errors.push(keyword);
        return {ok:false,keyword};
    };
    if (p.bot_hash !== 'test-bot' || !records) return fail('Invalid sticker scope');
    if (action === 'StickerList') return {ok:true,stickers:records.map(stickerMeta)};
    if (action === 'StickerSave') {
        const upload = bridge.uploads[p.upload_id];
        if (!upload || upload.bot_hash !== p.bot_hash || upload.bytes !== upload.size || upload.kind !== 'image')
            return fail('Sticker saved before image upload completed');
        const sticker = {id:'saved-'+(++bridge.nextSticker),name:p.name,scope:p.scope,mime:upload.mime,
            data_b64:btoa(upload.chunks.map(chunk => atob(chunk)).join(''))};
        records.push(sticker);
        return {ok:true,sticker:stickerMeta(sticker)};
    }
    const index = records.findIndex(sticker => sticker.id === p.id);
    if (index < 0) return fail('Sticker not found in requested scope');
    const sticker = records[index];
    switch (action) {
        case 'StickerRead':
            if (p.index !== 0) return fail('Invalid sticker chunk index');
            return {ok:true,id:sticker.id,index:0,mime:sticker.mime,size:atob(sticker.data_b64).length,
                data_b64:sticker.data_b64,complete:true};
        case 'StickerSelect': {
            const id = 'upload-'+Object.keys(bridge.uploads).length;
            const size = atob(sticker.data_b64).length;
            bridge.uploads[id] = {bot_hash:p.bot_hash,name:sticker.name,kind:'image',mime:sticker.mime,
                size,bytes:size,chunks:[sticker.data_b64]};
            return {ok:true,upload_id:id};
        }
        case 'StickerRename':
            sticker.name = p.name;
            return {ok:true,sticker:stickerMeta(sticker)};
        case 'StickerDelete':
            records.splice(index,1);
            return {ok:true};
    }
}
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
        case 'StickerList': case 'StickerRead': case 'StickerSelect':
        case 'StickerSave': case 'StickerRename': case 'StickerDelete':
            result = stickerReply(action, p); break;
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
</script><iframe id="plugin" src="/index.html"></iframe></body></html>'''.replace(
    '__STICKER_PNG__', base64.b64encode(PNG).decode('ascii'),
)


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
            '.search-form,.search-results,.result,.search-msg-head,input,label,.segmented,.segmented button,' +
            '.sticker-library,.sticker-toolbar,.sticker-search-row,.sticker-grid,.sticker,.sticker-select,.sticker-actions')]) {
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


@pytest.mark.parametrize(('width', 'height'), [(973, 525), (320, 844)])
def test_upload_file_entry_is_visible_and_opens_multiple_chooser(console_page, width, height):
    ui = console_page
    ui.page.set_viewport_size({'width': width, 'height': height})
    upload = ui.frame.get_by_role('button', name='上传文件', exact=True)
    expect(upload).to_be_visible()
    expect(upload).to_be_enabled()
    expect(upload).to_be_in_viewport()
    toolbar = ui.frame.locator('.tools')
    expect(upload).to_have_text('')
    icons = toolbar.locator('#mention, #stickers, #image, #uploadFile')
    assert icons.evaluate_all('''buttons => {
        const rects = buttons.map(button => button.getBoundingClientRect());
        return buttons.map(button => button.id).join(',') === 'mention,stickers,image,uploadFile'
            && rects.every(rect => rect.width === rects[0].width && rect.height === rects[0].height)
            && rects.every((rect, i) => i === 0 || rect.left >= rects[i - 1].right);
    }''')
    assert upload.evaluate('''button => {
        const rect = button.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return rect.left >= 0 && rect.right <= innerWidth && rect.top >= 0 && rect.bottom <= innerHeight
            && button.contains(hit);
    }''')
    with ui.page.expect_file_chooser() as chooser:
        upload.click()
    assert chooser.value.is_multiple()
    chooser.value.set_files([file_payload('responsive.png', True), file_payload('responsive.txt')])
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(2)
    expect(ui.frame.locator('#editor .edit-image')).to_have_count(0)
    ui.idle()
    assert [(p['name'], p['kind']) for p in ui.requests('UploadBegin')] == [
        ('responsive.png', 'file'), ('responsive.txt', 'file'),
    ]
    assert ui.sends() == []


@pytest.mark.parametrize(('width', 'height', 'color_scheme'), [(973, 525, 'light'), (320, 844, 'dark')])
def test_sticker_search_scope_preview_and_draft_only(console_page, width, height, color_scheme):
    ui = console_page
    ui.page.set_viewport_size({'width': width, 'height': height})
    ui.page.emulate_media(color_scheme=color_scheme)
    ui.frame.locator('#editor').fill('保留原草稿')
    ui.frame.locator('#stickers').click()
    library = ui.frame.locator('.sticker-library')
    search = library.locator('input[aria-label="搜索表情名称"]')
    expect(library).to_be_visible()
    expect(search).to_be_in_viewport()
    expect(library.locator('.sticker:visible')).to_have_count(15)
    expect(library.locator('.sticker-actions[hidden]')).to_have_count(15)
    expect(library.locator('.sticker-actions:visible')).to_have_count(0)
    expect(library.get_by_role('button', name='管理', exact=True)).to_be_visible()
    assert_no_horizontal_overflow(ui, '#dialogBody')

    search.fill('表情15')
    expect(library.locator('.sticker:visible .sticker-name')).to_have_text(['机器人表情15'])
    expect(library.locator('.sticker[hidden]')).to_have_count(14)
    select = library.get_by_role('button', name='插入表情 机器人表情15', exact=True)
    preview = select.locator('.sticker-image img')
    expect(preview).to_be_visible()
    expect(preview).to_have_js_property('naturalWidth', 1)
    expect(preview).to_have_js_property('complete', True)
    assert any(p['id'] == 'bot-15' and p['scope'] == 'bot' and p['index'] == 0
               for p in ui.requests('StickerRead'))

    library.locator('.segmented button[data-value="global"]').click()
    expect(search).to_have_value('表情15')
    expect(library.locator('.sticker:visible')).to_have_count(0)
    expect(library.locator('.sticker-empty')).to_be_visible()
    expect(library.locator('.sticker-empty')).to_contain_text('没有匹配的表情')
    search.fill('表情')
    expect(library.locator('.sticker:visible .sticker-name')).to_have_text(['全局表情'])
    assert ui.requests('StickerList')[-1]['scope'] == 'global'
    library.locator('.segmented button[data-value="bot"]').click()
    expect(search).to_have_value('表情')
    expect(library.locator('.sticker:visible')).to_have_count(15)
    assert ui.requests('StickerList')[-1]['scope'] == 'bot'
    search.fill('不存在的名字')
    expect(library.locator('.sticker:visible')).to_have_count(0)
    expect(library.locator('.sticker-empty')).to_contain_text('没有匹配的表情')
    expect(library.locator('.sticker-empty')).to_contain_text('清空搜索')
    search.fill('表情15')
    expect(preview).to_have_js_property('naturalWidth', 1)
    select.click()
    expect(ui.frame.locator('#overlay')).to_be_hidden()
    expect(ui.frame.locator('#editor')).to_contain_text('保留原草稿')
    expect(ui.frame.locator('#editor .edit-image')).to_have_count(1)
    ui.idle()
    selected = ui.requests('StickerSelect')
    assert len(selected) == 1
    assert (selected[0]['bot_hash'], selected[0]['scope'], selected[0]['id']) == ('test-bot', 'bot', 'bot-15')
    assert ui.requests('UploadBegin') == []
    assert ui.sends() == []


@pytest.mark.parametrize('scope', ['bot', 'global'])
def test_sticker_management_dialogs_and_upload_preserve_scope(console_page, scope):
    ui = console_page
    ui.frame.locator('#stickers').click()
    library = ui.frame.locator('.sticker-library')
    if scope == 'global':
        library.locator('.segmented button[data-value="global"]').click()
    original_names = [f'机器人表情{n:02}' for n in range(1, 16)] if scope == 'bot' else ['全局表情']
    original_name = original_names[0]
    original_id = 'bot-01' if scope == 'bot' else 'global-01'
    expect(library.locator('.sticker:visible .sticker-name')).to_have_text(original_names)
    expect(library.locator('.sticker-actions[hidden]')).to_have_count(len(original_names))
    expect(library.locator('.sticker-actions:visible')).to_have_count(0)
    library.get_by_role('button', name='管理', exact=True).click()
    expect(library.get_by_role('button', name='完成', exact=True)).to_be_visible()
    expect(library.locator('.sticker-actions:visible')).to_have_count(len(original_names))

    dialogs = []

    def respond(kind, message, answer):
        def handle(dialog):
            dialogs.append((dialog.type, dialog.message))
            assert dialog.type == kind
            assert dialog.message == message
            if answer is None:
                dialog.dismiss()
            else:
                dialog.accept(answer)
        ui.page.once('dialog', handle)

    card = library.get_by_role('button', name='插入表情 ' + original_name, exact=True).locator('..')
    respond('prompt', '新名称', None)
    card.get_by_role('button', name='重命名', exact=True).click()
    expect(card).to_be_visible()
    assert ui.requests('StickerRename') == []
    renamed = original_name + '已改名'
    respond('prompt', '新名称', renamed)
    card.get_by_role('button', name='重命名', exact=True).click()
    card = library.get_by_role('button', name='插入表情 ' + renamed, exact=True).locator('..')
    expect(card).to_be_visible()
    expect(library.get_by_role('button', name='完成', exact=True)).to_be_visible()
    expect(card.locator('.sticker-actions')).to_be_visible()
    rename_requests = ui.requests('StickerRename')
    assert len(rename_requests) == 1
    assert rename_requests[0]['name'] == renamed

    confirm_message = '确认删除表情包「' + renamed + '」？'
    respond('confirm', confirm_message, None)
    card.get_by_role('button', name='删除', exact=True).click()
    expect(card).to_be_visible()
    assert ui.requests('StickerDelete') == []
    respond('confirm', confirm_message, '')
    card.get_by_role('button', name='删除', exact=True).click()
    expect(library.get_by_role('button', name='插入表情 ' + renamed, exact=True)).to_have_count(0)
    expect(library.locator('.sticker:visible')).to_have_count(len(original_names) - 1)
    assert len(ui.requests('StickerDelete')) == 1

    respond('prompt', '表情包名称', None)
    with ui.page.expect_file_chooser() as cancelled_upload:
        library.get_by_role('button', name='上传表情', exact=True).click()
    cancelled_upload.value.set_files([file_payload('cancelled.png', True)])
    ui.idle()
    assert ui.requests('UploadBegin') == []
    assert ui.requests('StickerSave') == []
    uploaded_name = '新增表情' + scope
    respond('prompt', '表情包名称', uploaded_name)
    with ui.page.expect_file_chooser() as upload:
        library.get_by_role('button', name='上传表情', exact=True).click()
    upload.value.set_files([file_payload('saved.png', True)])
    saved = library.get_by_role('button', name='插入表情 ' + uploaded_name, exact=True)
    expect(saved).to_be_visible()
    expect(saved.locator('.sticker-image img')).to_have_js_property('naturalWidth', 1)
    expect(library.locator('.sticker:visible')).to_have_count(len(original_names))
    expect(library.get_by_role('button', name='完成', exact=True)).to_be_visible()
    expect(library.locator('.sticker-actions:visible')).to_have_count(len(original_names))
    ui.idle()
    assert len(dialogs) == 6
    assert [(p['name'], p['kind']) for p in ui.requests('UploadBegin')] == [('saved.png', 'image')]
    assert [base64.b64decode(p['data_b64']) for p in ui.requests('UploadChunk')] == [PNG]
    saved_requests = ui.requests('StickerSave')
    assert len(saved_requests) == 1
    assert saved_requests[0]['name'] == uploaded_name
    for action in ['StickerRename', 'StickerDelete', 'StickerSave']:
        request = ui.requests(action)[0]
        assert (request['bot_hash'], request['scope']) == ('test-bot', scope)
        if action != 'StickerSave':
            assert request['id'] == original_id

    other_scope = 'global' if scope == 'bot' else 'bot'
    other_names = ['全局表情'] if scope == 'bot' else [f'机器人表情{n:02}' for n in range(1, 16)]
    library.locator(f'.segmented button[data-value="{other_scope}"]').click()
    expect(library.locator('.sticker:visible .sticker-name')).to_have_text(other_names)
    library.locator(f'.segmented button[data-value="{scope}"]').click()
    expect(library.locator('.sticker:visible .sticker-name')).to_have_text(original_names[1:] + [uploaded_name])
    search = library.locator('input[aria-label="搜索表情名称"]')
    search.fill(uploaded_name)
    expect(library.locator('.sticker:visible')).to_have_count(1)
    library.get_by_role('button', name='完成', exact=True).click()
    expect(library.locator('.sticker-actions:visible')).to_have_count(0)
    expect(library.get_by_role('button', name='管理', exact=True)).to_be_visible()
    ui.frame.locator('#dialogClose').click()
    ui.frame.locator('#stickers').click()
    expect(search).to_have_value('')
    expect(library.locator('.sticker:visible')).to_have_count(len(original_names))
    expect(library.locator('.sticker-actions[hidden]')).to_have_count(len(original_names))
    expect(library.get_by_role('button', name='管理', exact=True)).to_be_visible()
    expect(ui.frame.locator('#editor .edit-image')).to_have_count(0)
    expect(ui.frame.locator('#attachments .attachment')).to_have_count(0)
    assert ui.sends() == []
