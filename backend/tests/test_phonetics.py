import pytest

from elens_backend.phonetics import ipa_to_kk, normalize_ipa


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("'ti:tʃә", "ˈtiːtʃə"),  # 舊式：' 主重音、i: 長音、西里爾 ә
        ("'mænidʒә", "ˈmænɪdʒə"),  # 舊式的 i 是短母音 ɪ
        ("hєә", "heə"),  # є 加 ә 是雙母音 eə
        ("'faiә", "ˈfaɪə"),
        ("gou", "ɡoʊ"),  # 少數已是美式
        ("ә.bri:vi'eiʃәn", "əˌbriːvɪˈeɪʃən"),  # . 是次重音
        ("'wɒ:tә", "ˈwɔːtə"),
        ("ˌæsɪ'dɒfələs", "ˌæsɪˈdɒfələs"),  # 新式：i、u 不再轉換
        ("ə'kuːstɪkəlɪ", "əˈkuːstɪkəlɪ"),
        ("dæns. dɑ:ns", "dæns"),  # 多種念法只取第一個
        ("kɑ:'lɔtə; 意大利语kɑ:r'lɔ:ttɑ:", "kɑːˈlɒtə"),
        (",æbә'di:nʃә(r)", "ˌæbəˈdiːnʃə"),  # 括號裡可省略的音拿掉，開頭次重音保留
        (".rezә'veiʃәn", "ˌrezəˈveɪʃən"),
        ("[ˈɔ:ltmən", "ˈɔːltmən"),
        ("\xa0ə'lɑːmɪŋli", "əˈlɑːmɪŋli"),
    ],
)
def test_normalize_ipa(raw: str, expected: str) -> None:
    assert normalize_ipa(raw) == expected


@pytest.mark.parametrize("raw", ["", "-'ka:-", "'ɑ:ftәw\\\\:ld", "æf'^æni", "意大利语"])
def test_normalize_ipa_rejects_garbage(raw: str) -> None:
    assert normalize_ipa(raw) is None


@pytest.mark.parametrize(
    ("ipa", "word", "kk"),
    [
        ("ˈtiːtʃə", "teacher", "[ˋtitʃɚ]"),  # 字尾 -er 的 ə 捲舌成 ɚ
        ("ˈtiːtʃəz", "teachers", "[ˋtitʃɚz]"),
        ("kɑː", "car", "[kɑr]"),  # 拼字有 ar 才補 r
        ("ˈfɑːðə", "father", "[ˋfɑðɚ]"),
        ("rɪˈkɔːd", "record", "[rɪˋkɔrd]"),
        ("ˈwɔːtə", "water", "[ˋwɔtɚ]"),  # water 沒有 or：ɔ 不加 r
        ("nɪə", "near", "[nɪr]"),
        ("heə", "hair", "[hɛr]"),
        ("ʃʊə", "sure", "[ʃʊr]"),
        ("ˈfaɪə", "fire", "[ˋfaɪr]"),
        ("ˈsaɪəns", "science", "[ˋsaɪəns]"),  # 拼字沒有 r：不補
        ("aɪˈdɪə", "idea", "[aɪˋdɪə]"),
        ("ˈveərɪəs", "various", "[ˋvɛrɪəs]"),  # 後面已有 r：不重複補
        ("bɜːd", "bird", "[bɝd]"),
        ("ɡoʊ", "go", "[go]"),
        ("ˈɑːdvɑːk", "aardvark", "[ˋɑrdvɑrk]"),
        ("əˌbriːvɪˈeɪʃən", "abbreviation", "[əˌbrivɪˋeʃən]"),
        ("ˈsɒftweə", "software", "[ˋsɑftwɛr]"),
        ("ˈɔːθə", "author", "[ˋɔθɚ]"),  # 字尾 or 的 r 留給 ə
        ("ˈθɪətə", "theatre", "[ˋθɪətɚ]"),
        ("ˈhaɪə", "higher", "[ˋhaɪɚ]"),
    ],
)
def test_ipa_to_kk(ipa: str, word: str, kk: str) -> None:
    assert ipa_to_kk(ipa, word) == kk
