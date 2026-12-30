"""定数表 Excel 与 song_table.json 同步、章节号与曲库对应回归测试。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from LanotaPlugin import function, pages  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _load_seed_songs():
    return json.loads((ROOT / 'Data' / 'SongList' / 'song_list.json').read_text(encoding='utf-8'))


def test_song_table_json_regenerated_from_current_excel():
    excel_files = list((ROOT / 'Data' / 'excel_table').glob('*.xlsx'))
    assert len(excel_files) == 1
    converted = function.convert_excel_table_to_json(excel_files[0])
    saved = json.loads((ROOT / 'Data' / 'SongList' / 'song_table.json').read_text(encoding='utf-8'))
    assert saved == converted


def test_song_table_chapters_match_song_list_and_fixed_rows():
    songs = _load_seed_songs()
    chapters = {str(s.get('chapter')) for s in songs}
    table_data = json.loads((ROOT / 'Data' / 'SongList' / 'song_table.json').read_text(encoding='utf-8'))

    assert set(table_data).issubset(chapters)
    assert table_data['Inf-256'] == {'Master': '15.3'}
    assert table_data['Inf-260'] == {'Master': '15.6'}
    assert 'Inf-257' not in table_data

    groups = pages.table_groups(songs, table_data)
    rows_all = [row for rows in groups.values() for row in rows]
    assert not [r for r in rows_all if str(r['name']).startswith('未找到歌曲')]
    assert not [r for r in rows_all if 'Starbowscapes' in str(r['name'])]

    eternally = [r for r in rows_all if r['name'] == 'Eternally']
    interroban = [r for r in rows_all if '!nterroban' in str(r['name'])]
    assert len(eternally) == 1 and eternally[0]['constant'] == '15.3'
    assert len(interroban) == 1 and interroban[0]['constant'] == '15.6'
