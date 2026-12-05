"""发送行为回归：真实 OlivOS SDK，仅将 QQ HTTP 传输替换为进程内响应。"""
import base64
import json
import sys
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import OlivOS
import pytest
from OlivOS.adapter.qqGuild import qqGuildv2SDKCommon as sdk

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from QQOfficialConsole import errors, media, outgoing, passive, send, store


@pytest.fixture
def harness(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    bot = OlivOS.API.bot_info_T(id=int(uuid.uuid4().int % 10**12), platform_sdk='qqGuildv2_link',
                                platform_platform='qqGuild', platform_model='public')
    event = SimpleNamespace(bot_info=bot, data=SimpleNamespace(extend={}))
    database = store.Store(tmp_path / 'db')
    pool = passive.PassivePool(database)
    attachments = media.MediaManager(tmp_path)
    calls = []
    replies = []

    def request(method, url, **kwargs):
        data = kwargs.get('data')
        if isinstance(data, str):
            data = json.loads(data)
        calls.append((method, url, data))
        if url.endswith('/prepare'):
            status, body = 200, {'upload_id': 'upload', 'presigned_url': 'https://local.invalid/upload'}
        elif url == 'https://local.invalid/upload':
            status, body = 200, {}
        elif url.endswith('/complete'):
            status, body = 200, {'image_id': 'temporary', 'url': 'https://local.invalid/image'}
        elif method == 'DELETE':
            status, body = 200, {}
        else:
            status, body = replies.pop(0) if replies else (200, {'id': 'sent', 'ext_info': {'ref_idx': 'REFIDX_sent'}})
        return SimpleNamespace(status_code=status, text=json.dumps(body), headers={'ETag': '0123456789abcdef'})

    monkeypatch.setattr(sdk, 'getTokenNow', lambda bot_info: 'local-token')
    monkeypatch.setattr(sdk.req, 'request', request)
    monkeypatch.setitem(sdk.sdkSelfInfo, bot.hash, {'id': 'bot', 'username': 'bot'})
    monkeypatch.setattr(sdk, '_get_qq_group_self_open_id', lambda *args, **kwargs: 'bot')
    monkeypatch.setattr(sdk, '_enqueue_qq_group_tier1', lambda *args, **kwargs: None)
    monkeypatch.setattr(sdk, '_enqueue_qq_group_warm', lambda *args, **kwargs: None)
    sender = send.Sender(event, pool, attachments)
    state = SimpleNamespace(bot=bot, event=event, pool=pool, media=attachments, sender=sender,
                            calls=calls, replies=replies)
    yield state
    database.close()


def payload(h, **kw):
    return {'bot_hash': h.bot.hash, 'chat_type': 'qq_group', 'chat_id': 'group',
            'kind': 'text', 'text': 'hello', **kw}


def incoming(h, msg_id, *, chat_type='qq_group', age=0):
    private = chat_type == 'qq_private'
    if not private:
        permission = OlivOS.qqGuildv2SDK.PAYLOAD.rxPacket({
            'op': 0, 's': 1, 't': 'GROUP_MSG_RECEIVE',
            'd': {'group_openid': 'group', 'timestamp': int(time.time())},
        })
        OlivOS.API.Event(OlivOS.qqGuildv2SDK.event(permission, h.bot))
    packet = OlivOS.qqGuildv2SDK.PAYLOAD.rxPacket({
        'op': 0, 's': 1, 't': 'C2C_MESSAGE_CREATE' if private else 'GROUP_MESSAGE_CREATE',
        'd': {'id': msg_id, 'author': {'member_openid': 'member', 'user_openid': 'user', 'allow_proactive_msg': True},
              'group_openid': 'group', 'content': 'incoming', 'timestamp': int(time.time()) - age},
    })
    return OlivOS.API.Event(OlivOS.qqGuildv2SDK.event(packet, h.bot))


def upload(h):
    image = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/aXcAAAAASUVORK5CYII=')
    ident = h.media.begin('pixel.png', len(image), 'image/png', h.bot.hash)['upload_id']
    h.media.chunk(ident, 0, base64.b64encode(image).decode(), h.bot.hash)
    return ident, Path(h.media.resolve(ident, h.bot.hash))


def sent_requests(h):
    return [(url, body) for method, url, body in h.calls
            if method == 'POST' and (url.endswith('/messages') or url.endswith('/stream_messages'))]


def card(**content):
    return {'type': 'tuwen', 'content': {
        'title': '标题', 'description': '描述', 'url': 'https://example.com/',
        'pic_url': 'https://example.com/image.png', **content}}


def test_card_group_passive_retry_quote_keyboard(harness):
    h = harness
    incoming(h, 'token')
    h.event.data.group_id = 'group'
    h.event.data.extend = {'qq_message_id': 'original', 'qq_msg_idx': 'REFIDX_original'}
    keyboard = {'content': {'rows': [{'buttons': [{'action': {'permission': {'type': 2}}}]}]}}
    h.replies.extend([(400, {'code': 40034024, 'message': 'expired'}), (200, {'id': 'sent'})])
    result = h.sender.send(payload(h, kind='card', card=card(), quote_id='original', keyboard=keyboard))
    assert result['ok'] and result['channel'] == 'active'
    requests = sent_requests(h)
    assert len(requests) == 2
    for url, body in requests:
        assert url.endswith('/groups/group/messages')
        assert body['msg_type'] == 8 and body['card'] == card()
        assert body['message_reference'] == {'message_id': 'REFIDX_original'}
        assert body['keyboard'] == keyboard
    assert requests[0][1]['msg_id'] == 'token' and requests[0][1]['msg_seq'] == 1
    assert 'msg_id' not in requests[1][1]


def test_card_private_ordinary_post(harness):
    h = harness
    incoming(h, 'incoming', chat_type='qq_private')
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user', kind='card', card=card()))
    assert result['ok'] and result['channel'] == 'passive'
    url, body = sent_requests(h)[0]
    assert url.endswith('/users/user/messages')
    assert body['msg_type'] == 8 and body['card'] == card() and body['msg_id'] == 'incoming'
    assert not h.pool.candidates(h.bot.hash, 'qq_private', 'user')


def test_card_private_active_default_type_quote_keyboard(harness):
    h = harness
    keyboard = {'id': 'template'}
    value = card()
    del value['type']
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user', kind='card',
                                   card=value, quote_id='REFIDX_original', keyboard=keyboard))
    assert result['ok'] and result['channel'] == 'active'
    url, body = sent_requests(h)[0]
    assert url.endswith('/users/user/messages')
    assert body['msg_type'] == 8 and body['card'] == card()
    assert body['message_reference'] == {'message_id': 'REFIDX_original'}
    assert body['keyboard'] == keyboard
    assert 'type' not in value


@pytest.mark.parametrize('content', [
    {'title': 'x', 'description': 'y'},
    {'title': 'x' * 50, 'description': 'y' * 200,
     'url': 'https://a/' + 'x' * 1014, 'pic_url': 'https://b/' + 'x' * 1014},
])
def test_card_sdk_boundaries_accepted(harness, content):
    result = harness.sender.send(payload(harness, kind='card', card=card(**content)))
    assert result['ok']
    assert sent_requests(harness)[0][1]['card'] == card(**content)


@pytest.mark.parametrize('content', [
    {'title': ''}, {'title': 'x' * 51}, {'title': None},
    {'description': ''}, {'description': 'x' * 201}, {'description': 1},
    {'url': ''}, {'url': 'http://example.com'}, {'url': 'https://'},
    {'url': 'https://a/' + 'x' * 1015}, {'url': None},
    {'pic_url': ''}, {'pic_url': 'http://example.com/image'}, {'pic_url': 'https://'},
    {'pic_url': 'https://a/' + 'x' * 1015}, {'pic_url': None},
])
def test_card_sdk_invalid_content_has_no_http(harness, content):
    result = harness.sender.send(payload(harness, kind='card', card=card(**content)))
    assert not result['ok'] and result['keyword'] == '图文卡片参数错误'
    assert not harness.calls


@pytest.mark.parametrize('invalid', [None, {}, {'type': 'other', 'content': {}},
                                    {'type': 'tuwen', 'content': None}])
def test_card_invalid_shape_has_no_http(harness, invalid):
    result = harness.sender.send(payload(harness, kind='card', card=invalid))
    assert not result['ok'] and result['keyword'] == '图文卡片参数错误'
    assert not harness.calls


def test_card_invalid_keyboard_quote_and_uploaded_image(harness):
    h = harness
    result = h.sender.send(payload(h, kind='card', card=card(), keyboard={'content': {'rows': 'bad'}}))
    assert result['keyword'] == '键盘参数错误'
    result = h.sender.send(payload(h, kind='card', card=card(), quote_id='unmapped'))
    assert result['keyword'] == '引用ID无效'
    ident, path = upload(h)
    result = h.sender.send(payload(h, kind='card', card=card(), images=[{'upload_id': ident}]))
    assert result['keyword'] == '图文卡片不支持上传图片' and not path.exists()
    assert not h.calls


def test_card_http_failure_does_not_retry_unrelated_error(harness):
    h = harness
    incoming(h, 'token')
    h.replies.append((400, {'code': 40034006, 'message': 'blocked'}))
    result = h.sender.send(payload(h, kind='card', card=card()))
    assert not result['ok'] and result['keyword'] == '内容违规'
    assert len(sent_requests(h)) == 1
    assert sent_requests(h)[0][1]['msg_id'] == 'token'


def test_passive_pool_retries_invalid_credentials_then_active(harness):
    h = harness
    incoming(h, 'first', age=2)
    incoming(h, 'second', age=1)
    h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'plugin-only')
    h.replies.extend([(400, {'code': 40034024, 'message': 'expired'}),
                      (400, {'code': 40034024, 'message': 'expired'}),
                      (200, {'id': 'sent'})])
    result = h.sender.send(payload(h))
    assert result['ok'] and result['channel'] == 'active' and result['message_id'] == 'sent'
    bodies = [body for _, body in sent_requests(h)]
    assert bodies[0]['msg_id'] == 'first' and bodies[0]['msg_seq'] == 1
    assert bodies[1]['msg_id'] == 'second'
    assert 'msg_id' not in bodies[2] and 'event_id' not in bodies[2]
    assert h.pool.candidates(h.bot.hash, 'qq_group', 'group')[0]['used_count'] == 0


def test_passive_unrelated_error_does_not_retry(harness):
    h = harness
    incoming(h, 'token')
    h.replies.append((400, {'code': 40034006, 'message': 'blocked'}))
    result = h.sender.send(payload(h))
    assert not result['ok'] and result['keyword'] == '内容违规'
    assert len(sent_requests(h)) == 1
    assert sent_requests(h)[0][1]['msg_id'] == 'token'


def test_force_active_bypasses_available_token(harness):
    h = harness
    incoming(h, 'unused')
    result = h.sender.send(payload(h, force_active=True))
    assert result['ok'] and result['channel'] == 'active'
    assert 'msg_id' not in sent_requests(h)[0][1]
    result = h.sender.send(payload(h))
    assert result['ok'] and result['channel'] == 'passive'
    assert sent_requests(h)[1][1]['msg_id'] == 'unused'
    assert sent_requests(h)[1][1]['msg_seq'] == 1


def test_runtime_send_hook_preserves_shared_pool_signature(harness, monkeypatch):
    h = harness
    common = sdk.event_action_common
    monkeypatch.setattr(OlivOS, outgoing._STATE_KEY, None, raising=False)
    monkeypatch.setattr(outgoing, '_trace', lambda *_: None)
    monkeypatch.setattr(common, outgoing._HOOK_FLAG, False, raising=False)
    monkeypatch.setattr(common, '_send_qq_api', staticmethod(common._send_qq_api))
    outgoing.install(None)
    incoming(h, 'hook-token')
    result = h.sender.send(payload(h))
    assert result['ok'] and result['channel'] == 'passive'
    assert sent_requests(h)[0][1]['msg_id'] == 'hook-token'


def test_revoked_group_proactive_grant_does_not_use_history(harness):
    h = harness
    incoming(h, 'token')
    sdk._record_qq_pool_permission(h.bot.hash, 'qq_group', 'group', False, int(time.time()))
    h.replies.append((403, {'code': 40034105, 'message': 'active rejected'}))
    result = h.sender.send(payload(h))
    assert not result['ok'] and result['keyword'] == '主动无权限'
    assert len(sent_requests(h)) == 1 and 'msg_id' not in sent_requests(h)[0][1]
    result = h.sender.send(payload(h, reply_msg_id='token'))
    assert result['ok'] and result['channel'] == 'passive'
    assert sent_requests(h)[1][1]['msg_id'] == 'token'
    assert sent_requests(h)[1][1]['msg_seq'] == 1


@pytest.mark.parametrize('status,code,fallback', [(400, 22006, True), (400, 40007, False),
                                                    (429, 50002, False), (429, 22006, False), (500, 50001, False)])
def test_private_stream_fallback_policy(harness, status, code, fallback):
    h = harness
    h.replies.append((status, {'code': code, 'message': 'stream failure'}))
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user', force_active=True,
                                   is_wakeup=True))
    requests = sent_requests(h)
    assert requests[0][0].endswith('/users/user/stream_messages')
    assert requests[0][1]['content_raw'] == 'hello'
    assert requests[0][1]['content_type'] == 'text' and requests[0][1]['is_wakeup'] is True
    assert len(requests) == (2 if fallback else 1)
    assert result['ok'] is fallback
    if fallback:
        assert requests[1][0].endswith('/users/user/messages')
        assert requests[1][1]['content'] == 'hello' and result['channel'] == 'active'
    else:
        assert result['error_code'] == code and result['channel'] == 'stream'


def test_private_stream_success(harness):
    h = harness
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user', kind='markdown',
                                   markdown='**hello**'))
    assert result['ok'] and result['channel'] == 'stream'
    assert result['ref_idx'] == 'REFIDX_sent'
    assert sent_requests(h)[0][1]['content_type'] == 'markdown'

def test_private_stream_transport_error_does_not_fallback(harness, monkeypatch):
    h = harness
    attempts = []

    def offline(method, url, **kwargs):
        attempts.append(url)
        raise OSError('offline')

    monkeypatch.setattr(sdk.req, 'request', offline)
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user'))
    assert not result['ok'] and result['channel'] == 'stream'
    assert len(attempts) == 1 and attempts[0].endswith('/users/user/stream_messages')


@pytest.mark.parametrize('status,deleted', [(200, True), (400, True), (500, False)])
def test_image_remote_and_local_cleanup(harness, status, deleted):
    h = harness
    ident, path = upload(h)
    h.replies.append((status, {'id': 'sent'} if status == 200 else {'code': 22006, 'message': 'no'}))
    result = h.sender.send(payload(h, kind='markdown', markdown='picture {{img_a}}',
                                   images=[{'upload_id': ident, 'marker': 'img_a'}]))
    assert result['ok'] is (status == 200)
    assert not path.exists()
    image = h.sender.sent_images[0]
    assert image['marker'] == 'img_a' and image['mime'] == 'image/png'
    assert base64.b64decode(h.media.read_sent_chunk(image, 0, 30)['data_b64']).startswith(b'\x89PNG')
    assert any(url.endswith('/prepare') for _, url, _ in h.calls)
    assert any(url == 'https://local.invalid/upload' for _, url, _ in h.calls)
    assert any(url.endswith('/complete') for _, url, _ in h.calls)
    assert any(method == 'DELETE' and url.endswith('/temporary/delete') for method, url, _ in h.calls) is deleted
    body = sent_requests(h)[0][1]
    assert 'https://local.invalid/image' in body['markdown']['content']


def test_invalid_image_request_cleans_temp_without_network(harness):
    h = harness
    ident, path = upload(h)
    result = h.sender.send(payload(h, kind='markdown', markdown='no marker',
                                   images=[{'upload_id': ident, 'marker': 'img_a'}]))
    assert result['keyword'] == '图片标记无效' and not path.exists()
    assert not h.calls


def test_at_conversion_and_everyone_confirmation(harness):
    h = harness
    result = h.sender.send(payload(h, at=[{'id': 'alice_1'}]))
    assert result['ok']
    body = sent_requests(h)[0][1]
    assert body['msg_type'] == 2 and body['markdown']['content'] == 'hello ' + sdk.markdown_tag.at_user('alice_1')
    result = h.sender.send(payload(h, at=[{'id': 'all'}]))
    assert result['keyword'] == '无权限或未确认@全体'
    result = h.sender.send(payload(h, at=[{'id': 'all'}], at_all_confirmed=True))
    assert result['ok'] and '<qqbot-at-everyone />' in sent_requests(h)[-1][1]['markdown']['content']
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user', text='<qqbot-at-everyone />',
                                   at_all_confirmed=True))
    assert result['keyword'] == '无权限或未确认@全体'


def test_long_text_is_not_blocked_locally(harness):
    # QQ 官方机器人没有 3000 字上限：带 @ 标签展开后的长正文也照常发出。
    h = harness
    assert h.sender.send(payload(h, text='界' * 3000))['ok']
    assert h.sender.send(payload(h, text='界' * 3001))['ok']
    tag = sdk.markdown_tag.at_user('alice')
    assert h.sender.send(payload(h, text='x' * (2999 - len(tag)), at=[{'id': 'alice'}]))['ok']
    assert h.sender.send(payload(h, text='x' * (3000 - len(tag)), at=[{'id': 'alice'}]))['ok']
    assert len(sent_requests(h)) == 4


def test_quote_resolution_and_rejection(harness):
    h = harness
    h.event.data.group_id = 'group'
    h.event.data.extend = {'qq_message_id': 'original', 'qq_msg_idx': 'REFIDX_original'}
    result = h.sender.send(payload(h, quote_id='original'))
    assert result['ok']
    assert sent_requests(h)[0][1]['message_reference'] == {'message_id': 'REFIDX_original'}
    result = h.sender.send(payload(h, quote_id='unmapped'))
    assert result['keyword'] == '引用ID无效'
    result = h.sender.send(payload(h, quote_id='REFIDX_original', at=[{'id': 'alice'}]))
    assert result['keyword'] == '请将引用转换为Markdown引用块'
    assert len(sent_requests(h)) == 1


def test_errors_sanitize_and_pending_review():
    result = errors.result({'active': True, 'data': {'pending_review': True,
        'response': {'data': {'ext_info': {'ref_idx': 'REFIDX_1'}}}}}, 'active')
    assert result['keyword'] == '审核中' and result['ref_idx'] == 'REFIDX_1'
    assert result['pending_review'] and result['channel'] == 'active'
    result = errors.result({'active': False, 'data': {'error_code': '40034006', 'error': 'secret'}})
    assert result['keyword'] == '内容违规' and result['error_code'] == 40034006
    assert 'message' not in result


def test_long_markdown_stream_reuses_one_passive_sequence(harness):
    h = harness
    h.pool.add(h.bot.hash, 'qq_private', 'user', 'msg_id', 'incoming')
    h.replies.extend([(200, {'id': 'stream-1', 'ext_info': {'ref_idx': 'REFIDX_first'}}),
                      (200, {}), (200, {'ext_info': {'ref_idx': 'REFIDX_final'}})])
    content = '文' * 1201
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user',
                                   kind='markdown', markdown=content))
    bodies = [body for _, body in sent_requests(h)]
    assert result['ok'] and result['channel'] == 'stream'
    assert result['message_id'] == 'stream-1' and result['ref_idx'] == 'REFIDX_final'
    assert [body['index'] for body in bodies] == [0, 1, 2]
    assert [body['input_state'] for body in bodies] == [1, 1, 10]
    assert all(body['input_mode'] == 'append' and body['msg_id'] == 'incoming'
               and body['msg_seq'] == 1 for body in bodies)
    assert 'stream_msg_id' not in bodies[0]
    assert all(body['stream_msg_id'] == 'stream-1' for body in bodies[1:])
    assert ''.join(body['content_raw'] for body in bodies) == content
    assert h.pool.candidates(h.bot.hash, 'qq_private', 'user')[0]['used_count'] == 1


@pytest.mark.parametrize('response', [(400, {'code': 22006, 'message': 'rejected'}),
                                      (500, {'code': 50001, 'message': 'unknown'})])
def test_partial_stream_failure_never_falls_back(harness, response):
    h = harness
    h.replies.extend([(200, {'id': 'stream-1', 'ext_info': {'ref_idx': 'REFIDX_first'}}), response])
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user',
                                   kind='markdown', markdown='x' * 1001))
    assert not result['ok'] and result['channel'] == 'stream' and result['stream_started']
    assert result['message_id'] == 'stream-1' and result['ref_idx'] == 'REFIDX_first'
    assert len(sent_requests(h)) == 2
    assert all(url.endswith('/stream_messages') for url, _ in sent_requests(h))


def test_stream_missing_first_id_does_not_fallback(harness):
    h = harness
    h.replies.append((200, {}))
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user',
                                   kind='markdown', markdown='x' * 501))
    assert not result['ok'] and result['stream_started']
    assert result['channel'] == 'stream' and result['message_id'] is None
    assert len(sent_requests(h)) == 1


def test_partial_stream_transport_failure_keeps_first_id(harness, monkeypatch):
    h = harness
    request = sdk.req.request
    attempts = []

    def offline_after_first(method, url, **kwargs):
        attempts.append(url)
        if len(attempts) == 2:
            raise OSError('offline')
        return request(method, url, **kwargs)

    monkeypatch.setattr(sdk.req, 'request', offline_after_first)
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user',
                                   kind='markdown', markdown='x' * 501))
    assert not result['ok'] and result['stream_started'] and result['channel'] == 'stream'
    assert result['message_id'] == 'sent' and result['ref_idx'] == 'REFIDX_sent'
    assert len(attempts) == 2 and all(url.endswith('/stream_messages') for url in attempts)


def upload_file(h, bot=None):
    owner = bot or h.bot.hash
    data = b'not an image\x00'
    ident = h.media.begin('报告.zip', len(data), bot_hash=owner, kind='file')['upload_id']
    h.media.chunk(ident, 0, base64.b64encode(data).decode(), owner)
    return ident, Path(h.media.resolve(ident, owner, kind='file'))


@pytest.mark.parametrize('chat_type,type_chat', [('qq_group', 'qq_groups'), ('qq_private', 'qq_users')])
@pytest.mark.parametrize('failure', [None, 'upload', 'send', 'exception'])
def test_file_sdk_parameters_metadata_and_cleanup(harness, monkeypatch, chat_type, type_chat, failure):
    h = harness
    ident, path = upload_file(h)
    uploads = []

    def resource(event, local_path, chat_id, type_path, type_chat, file_name=None):
        uploads.append((event, local_path, chat_id, type_path, type_chat, file_name))
        assert Path(local_path).read_bytes() == b'not an image\x00'
        if failure == 'exception':
            raise RuntimeError('private path')
        return None if failure == 'upload' else 'private-file-info'

    monkeypatch.setattr(h.sender.action, 'setResourceUploadFast', resource)
    if failure == 'send':
        h.replies.append((400, {'code': 40007, 'message': 'denied'}))
    request = payload(h, kind='file', text='', chat_type=chat_type, files=[{'upload_id': ident}], force_active=True)
    result = h.sender.send(request)
    assert result['ok'] is (failure is None)
    assert result['files'] == h.sender.sent_files == [{'name': '报告.zip', 'size': 13}]
    assert h.sender.sent_images == [] and not list(h.media.sent.iterdir())
    assert not path.exists()
    assert uploads == [(h.event, str(path), 'group', 'files', type_chat, '报告.zip')]
    requests = sent_requests(h)
    assert len(requests) == (0 if failure in ('upload', 'exception') else 1)
    if requests:
        assert requests[0][1]['msg_type'] == 7
        assert requests[0][1]['media'] == {'file_info': 'private-file-info'}
        assert not requests[0][0].endswith('/stream_messages')
    assert not h.sender.send(request)['ok']
    assert len(uploads) == 1


def test_file_old_host_explicit_failure_and_cleanup(harness, monkeypatch):
    h = harness
    ident, path = upload_file(h)

    def old_upload(event, path, chat_id, type_path, type_chat):
        pytest.fail('old host upload must not be called')

    monkeypatch.setattr(h.sender.action, 'setResourceUploadFast', old_upload)
    result = h.sender.send(payload(h, kind='file', text='', files=[{'upload_id': ident}]))
    assert result['keyword'] == '当前宿主不支持文件'
    assert not path.exists() and not h.calls


def test_file_and_image_cross_type_send_preserves_upload(harness):
    h = harness
    ident, path = upload_file(h)
    result = h.sender.send(payload(h, text='', images=[{'upload_id': ident}]))
    assert not result['ok'] and path.exists() and not h.calls
    image, image_path = upload(h)
    result = h.sender.send(payload(h, kind='file', text='', files=[{'upload_id': image}]))
    assert not result['ok'] and image_path.exists() and not h.calls
    assert not list(h.media.sent.iterdir())


def test_file_cross_bot_send_cannot_consume(harness):
    h = harness
    ident, path = upload_file(h, bot='other')
    for request in (payload(h, kind='file', text='', files=[{'upload_id': ident}]),
                    payload(h, bot_hash='other', kind='file', text='', files=[{'upload_id': ident}])):
        assert not h.sender.send(request)['ok']
        assert path.exists() and not h.calls


@pytest.mark.parametrize('extra', [{'text': 'body'}, {'markdown': 'body'}, {'quote_id': 'REFIDX_x'},
                                  {'keyboard': {}}, {'at': [{'id': 'someone'}]}])
def test_file_mixed_content_rejected_and_cleaned(harness, extra):
    h = harness
    ident, path = upload_file(h)
    result = h.sender.send(payload(h, **{'kind': 'file', 'text': '', 'files': [{'upload_id': ident}], **extra}))
    assert result['keyword'] == '文件须单独发送' and not path.exists() and not h.calls


def test_file_count_must_be_exactly_one(harness):
    h = harness
    ids_and_paths = [upload_file(h), upload_file(h)]
    for files in ([], [{'upload_id': ident} for ident, _ in ids_and_paths]):
        result = h.sender.send(payload(h, kind='file', text='', files=files))
        assert result['keyword'] == '文件数量错误'
    assert all(not path.exists() for _, path in ids_and_paths) and not h.calls


def test_file_uses_existing_passive_credentials(harness, monkeypatch):
    h = harness
    incoming(h, 'file-token')
    ident, _ = upload_file(h)

    def resource(event, path, chat_id, type_path, type_chat, file_name=None):
        return 'file-info'

    monkeypatch.setattr(h.sender.action, 'setResourceUploadFast', resource)
    result = h.sender.send(payload(h, kind='file', text='', files=[{'upload_id': ident}]))
    assert result['ok'] and result['channel'] == 'passive'
    assert sent_requests(h)[0][1]['msg_id'] == 'file-token'


def test_incomplete_file_send_is_rejected_and_reclaimed(harness):
    h = harness
    ident = h.media.begin('partial.bin', 2, bot_hash=h.bot.hash, kind='file')['upload_id']
    h.media.chunk(ident, 0, base64.b64encode(b'x').decode(), h.bot.hash)
    path = h.media.temp / (ident + '.part')
    assert not h.sender.send(payload(h, kind='file', text='', files=[{'upload_id': ident}]))['ok']
    assert not path.exists() and not h.calls


@pytest.fixture
def legacy_dispatch(harness, monkeypatch):
    # 853a036^ 的真实签名：只有主动/长度回退开关，没有 use_passive_pool。
    # 当前 SDK 保留了相同的无池分支；仍走真实序号、HTTP、引用和错误处理。
    dispatch = harness.sender.action._send_qq_api

    def legacy(event, api, chat_type, chat_id, msg_id, event_id,
               allow_active_fallback=False, allow_length_fallback=True):
        return dispatch(event, api, chat_type, chat_id, msg_id, event_id,
                        allow_active_fallback=allow_active_fallback,
                        allow_length_fallback=allow_length_fallback, use_passive_pool=False)

    monkeypatch.setattr(harness.sender.action, '_send_qq_api', staticmethod(legacy))
    return harness


@pytest.mark.parametrize('chat_type,chat_id', [('qq_group', 'group'), ('qq_private', 'user')])
@pytest.mark.parametrize('kind', ['text', 'markdown', 'card', 'image', 'file'])
def test_legacy_ordinary_rotates_plugin_pool(legacy_dispatch, monkeypatch, chat_type, chat_id, kind):
    h = legacy_dispatch
    h.pool.add(h.bot.hash, chat_type, chat_id, 'msg_id', 'first', created_at=int(time.time()) - 2)
    h.pool.add(h.bot.hash, chat_type, chat_id, 'msg_id', 'second', created_at=int(time.time()) - 1)
    request = payload(h, chat_type=chat_type, chat_id=chat_id, kind=kind, quote_id='REFIDX_keep')
    uploaded = []

    def resource(event, path, target, type_path, type_chat, file_name=None):
        uploaded.append((target, type_path, type_chat, file_name))
        return 'attachment-info'

    monkeypatch.setattr(h.sender.action, 'setResourceUploadFast', resource)
    if kind == 'markdown':
        request.update(markdown='hello', quote_id=None, keyboard={'id': 'template'})
    elif kind == 'card':
        request['card'] = card()
    elif kind == 'image':
        ident, path = upload(h)
        request.update(kind='text', text='', images=[{'upload_id': ident}])
    elif kind == 'file':
        ident, path = upload_file(h)
        request.update(text='', quote_id=None, files=[{'upload_id': ident}])
    h.replies.extend([(400, {'code': 40034024}), (200, {'id': 'sent'})])
    result = h.sender.send(request)
    bodies = [body for _, body in sent_requests(h)]
    assert result['ok'] and result['channel'] == 'passive'
    assert [body['msg_id'] for body in bodies] == ['first', 'second']
    assert all(body['msg_seq'] == 1 for body in bodies)
    assert all(url.endswith('/messages') for url, _ in sent_requests(h))
    assert [(row['id_value'], row['used_count']) for row in h.pool.candidates(
        h.bot.hash, chat_type, chat_id)] == [('second', 1)]
    if request.get('quote_id'):
        assert all(body['message_reference'] == {'message_id': 'REFIDX_keep'} for body in bodies)
    if kind in ('image', 'file'):
        assert len(uploaded) == 1 and not path.exists()
        assert all(body['msg_type'] == 7 and body['media'] == {'file_info': 'attachment-info'} for body in bodies)
    elif kind == 'card':
        assert all(body['card'] == card() for body in bodies)
    elif kind == 'markdown':
        assert all(body['markdown'] == {'content': 'hello'} for body in bodies)
        assert all(body['keyboard'] == {'id': 'template'} for body in bodies)


@pytest.mark.parametrize('explicit_in_pool', [False, True])
@pytest.mark.parametrize('rejected', [False, True])
def test_legacy_explicit_reply_precedes_pool(legacy_dispatch, explicit_in_pool, rejected):
    h = legacy_dispatch
    h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'oldest', created_at=int(time.time()) - 5)
    if explicit_in_pool:
        h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'selected')
    if rejected:
        h.replies.append((400, {'code': 40034024}))
    result = h.sender.send(payload(h, reply_msg_id='selected'))
    assert result['ok'] and result['channel'] == 'passive'
    assert [body['msg_id'] for _, body in sent_requests(h)] == (['selected', 'oldest'] if rejected else ['selected'])
    rows = {row['id_value']: row for row in h.pool.candidates(h.bot.hash, 'qq_group', 'group')}
    assert rows['oldest']['used_count'] == int(rejected)
    if explicit_in_pool:
        assert ('selected' in rows) is not rejected
        if not rejected:
            assert rows['selected']['used_count'] == 1


@pytest.mark.parametrize('id_type,code', [('msg_id', 40034031), ('event_id', 40034025)])
def test_legacy_exhaustion_sends_active_preserving_quote(legacy_dispatch, id_type, code):
    h = legacy_dispatch
    h.pool.add(h.bot.hash, 'qq_group', 'group', id_type, 'expired')
    h.event.data.group_id = 'group'
    h.event.data.extend = {'qq_message_id': 'original', 'qq_msg_idx': 'REFIDX_original'}
    h.replies.extend([(400, {'code': code}), (200, {'id': 'sent'})])
    result = h.sender.send(payload(h, quote_id='original'))
    bodies = [body for _, body in sent_requests(h)]
    assert result['ok'] and result['channel'] == 'active'
    assert len(bodies) == 2 and bodies[0][id_type] == 'expired'
    assert not {'msg_id', 'event_id', 'msg_seq'} & bodies[1].keys()
    assert all(body['message_reference'] == {'message_id': 'REFIDX_original'} for body in bodies)
    assert not h.pool.candidates(h.bot.hash, 'qq_group', 'group')


@pytest.mark.parametrize('id_type,limit', [('msg_id', 4), ('event_id', 4)])
def test_legacy_sdk_local_exhaustion_rotates_without_http(legacy_dispatch, id_type, limit):
    h = legacy_dispatch
    # SDK 额度已被其他插件用尽，插件池仍有名额时，以 SDK 的拒绝为准。
    api = h.sender._api('qq_private', 'user')
    msg_id, event_id = ('spent', None) if id_type == 'msg_id' else (None, 'spent')
    for _ in range(limit):
        assert h.sender.action._prepare_qq_passive_message(h.event, api, 'qq_private', 'user', msg_id, event_id) is None
    h.pool.add(h.bot.hash, 'qq_private', 'user', id_type, 'spent', created_at=int(time.time()) - 2)
    h.pool.add(h.bot.hash, 'qq_private', 'user', 'msg_id', 'next', created_at=int(time.time()) - 1)
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user', kind='card', card=card()))
    assert result['ok'] and result['channel'] == 'passive'
    assert [body['msg_id'] for _, body in sent_requests(h)] == ['next']
    assert [row['id_value'] for row in h.pool.candidates(h.bot.hash, 'qq_private', 'user')] == ['next']


@pytest.mark.parametrize('status,code', [(408, 40034024), (429, 40034024), (500, 40034024),
                                      (403, 11253), (403, 40034105), (400, 40034006), (400, 40054005),
                                      (400, 40034025)])
def test_legacy_uncertain_or_unrelated_failure_never_rotates(legacy_dispatch, status, code):
    h = legacy_dispatch
    h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'unused')
    h.replies.append((status, {'code': code}))
    result = h.sender.send(payload(h, reply_msg_id='selected'))
    assert not result['ok'] and result['error_code'] == code
    assert [body['msg_id'] for _, body in sent_requests(h)] == ['selected']
    assert h.pool.candidates(h.bot.hash, 'qq_group', 'group')[0]['used_count'] == 0


def test_legacy_transport_failure_never_rotates(legacy_dispatch, monkeypatch):
    h = legacy_dispatch
    h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'unused')
    attempts = []

    def offline(method, url, **kwargs):
        attempts.append(json.loads(kwargs['data']))
        raise OSError('offline')

    monkeypatch.setattr(sdk.req, 'request', offline)
    result = h.sender.send(payload(h, reply_msg_id='selected'))
    assert not result['ok']
    assert [body['msg_id'] for body in attempts] == ['selected']
    assert h.pool.candidates(h.bot.hash, 'qq_group', 'group')[0]['used_count'] == 0


@pytest.mark.parametrize('partial', [{'partial': True}, {'message_id': 'already-sent'},
                                   {'results': [{'active': True}]}])
def test_legacy_partial_failure_never_rotates(legacy_dispatch, monkeypatch, partial):
    h = legacy_dispatch
    h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'unused')
    make_result = h.sender.action._make_api_result

    def partial_result(*args, **kwargs):
        raw = make_result(*args, **kwargs)
        raw['data'].update(partial)
        return raw

    monkeypatch.setattr(h.sender.action, '_make_api_result', staticmethod(partial_result))
    h.replies.append((400, {'code': 40034024}))
    result = h.sender.send(payload(h, reply_msg_id='selected'))
    assert not result['ok'] and result['partial']
    assert [body['msg_id'] for _, body in sent_requests(h)] == ['selected']
    assert h.pool.candidates(h.bot.hash, 'qq_group', 'group')[0]['used_count'] == 0


def test_legacy_force_active_ignores_explicit_event_and_pool(legacy_dispatch):
    h = legacy_dispatch
    h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'unused')
    h.event.data.group_id = 'group'
    h.event.data.extend = {'reply_msg_id': 'event-current'}
    result = h.sender.send(payload(h, force_active=True, reply_msg_id='selected'))
    assert result['ok'] and result['channel'] == 'active'
    assert not {'msg_id', 'event_id', 'msg_seq'} & sent_requests(h)[0][1].keys()
    assert h.pool.candidates(h.bot.hash, 'qq_group', 'group')[0]['used_count'] == 0


@pytest.mark.parametrize('has_target_token', [False, True])
def test_legacy_cross_chat_uses_only_target_pool(legacy_dispatch, has_target_token):
    h = legacy_dispatch
    h.event.data.group_id = 'source'
    h.event.data.extend = {'reply_msg_id': 'source-token', 'qq_message_id': 'source-token'}
    h.pool.add(h.bot.hash, 'qq_group', 'source', 'msg_id', 'source-token')
    h.pool.add(h.bot.hash, 'qq_private', 'group', 'msg_id', 'wrong-type')
    h.pool.add('other-bot', 'qq_group', 'group', 'msg_id', 'wrong-bot')
    if has_target_token:
        h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'target-token')
    result = h.sender.send(payload(h))
    assert result['ok'] and result['channel'] == ('passive' if has_target_token else 'active')
    assert sent_requests(h)[0][1].get('msg_id') == ('target-token' if has_target_token else None)
    assert h.pool.candidates(h.bot.hash, 'qq_group', 'source')[0]['used_count'] == 0


def test_legacy_without_plugin_pool_still_tries_explicit_then_active(legacy_dispatch):
    h = legacy_dispatch
    h.sender.pool = None
    h.replies.append((400, {'code': 40034024}))
    result = h.sender.send(payload(h, reply_msg_id='selected'))
    assert result['ok'] and result['channel'] == 'active'
    assert [body.get('msg_id') for _, body in sent_requests(h)] == ['selected', None]


def test_legacy_plugin_limit_moves_to_next_credential(legacy_dispatch):
    h = legacy_dispatch
    h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'one-use', max_count=1,
               created_at=int(time.time()) - 2)
    h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'next', created_at=int(time.time()) - 1)
    assert h.sender.send(payload(h))['ok']
    assert h.sender.send(payload(h))['ok']
    assert h.sender.send(payload(h))['ok']
    bodies = [body for _, body in sent_requests(h)]
    assert [body['msg_id'] for body in bodies] == ['one-use', 'next', 'next']
    assert [body['msg_seq'] for body in bodies] == [1, 1, 2]


def test_legacy_cross_chat_explicit_failure_uses_target_not_source(legacy_dispatch):
    h = legacy_dispatch
    h.event.data.group_id = 'source'
    h.event.data.extend = {'reply_msg_id': 'source-other'}
    h.pool.add(h.bot.hash, 'qq_group', 'source', 'msg_id', 'source-other')
    h.pool.add(h.bot.hash, 'qq_private', 'user', 'msg_id', 'target-token')
    h.replies.append((400, {'code': 40034024}))
    result = h.sender.send(payload(h, chat_type='qq_private', chat_id='user', reply_msg_id='selected'))
    assert result['ok'] and result['channel'] == 'passive'
    assert [body['msg_id'] for _, body in sent_requests(h)] == ['selected', 'target-token']
    assert all(url.endswith('/users/user/messages') for url, _ in sent_requests(h))
    assert h.pool.candidates(h.bot.hash, 'qq_group', 'source')[0]['used_count'] == 0


def test_legacy_expired_token_is_not_sent(legacy_dispatch):
    h = legacy_dispatch
    h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'expired',
               created_at=int(time.time()) - 3601, expire_at=int(time.time()) - 1)
    result = h.sender.send(payload(h))
    assert result['ok'] and result['channel'] == 'active'
    assert len(sent_requests(h)) == 1 and 'msg_id' not in sent_requests(h)[0][1]


def test_legacy_event_credential_is_not_rotated_for_msg_id_error(legacy_dispatch):
    h = legacy_dispatch
    h.pool.add(h.bot.hash, 'qq_group', 'group', 'event_id', 'event', created_at=int(time.time()) - 2)
    h.pool.add(h.bot.hash, 'qq_group', 'group', 'msg_id', 'next', created_at=int(time.time()) - 1)
    h.replies.append((400, {'code': 40034024}))
    result = h.sender.send(payload(h))
    assert not result['ok'] and result['error_code'] == 40034024
    assert len(sent_requests(h)) == 1 and sent_requests(h)[0][1]['event_id'] == 'event'
    assert len(h.pool.candidates(h.bot.hash, 'qq_group', 'group')) == 2
