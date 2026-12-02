const BAZI_WEIGHT_DETAIL_COM1 = require('../assets/data/bazi-weight-detail-com1.json');

const YEAR_WEIGHTS_BY_CYCLE_INDEX = [
  12, 9, 6, 7, 12, 5, 9, 8, 7, 8,
  15, 9, 16, 8, 8, 19, 12, 6, 8, 7,
  5, 15, 6, 16, 15, 7, 9, 12, 10, 7,
  15, 6, 5, 14, 14, 9, 7, 7, 9, 12,
  8, 7, 13, 5, 14, 5, 9, 17, 5, 7,
  12, 8, 8, 6, 19, 6, 8, 16, 10, 6
];

const MONTH_WEIGHTS = [6, 7, 18, 9, 5, 16, 9, 15, 18, 8, 9, 5];

const DAY_WEIGHTS = [
  5, 10, 8, 15, 16, 15, 8, 16, 8, 16,
  9, 17, 8, 17, 10, 8, 9, 18, 5, 15,
  10, 9, 8, 9, 15, 18, 7, 8, 16, 6
];

const HOUR_WEIGHTS = [16, 6, 7, 10, 9, 16, 10, 8, 8, 9, 6, 6];

const TIER_RULES = [
  { min: 0, max: 29, tier: 'low', message: 'Lower weight tier; interpret with balanced and practical guidance.' },
  { min: 30, max: 39, tier: 'mid', message: 'Mid weight tier; stable trend with gradual development potential.' },
  { min: 40, max: 49, tier: 'good', message: 'Good weight tier; above-average momentum and opportunities.' },
  { min: 50, max: 59, tier: 'high', message: 'High weight tier; strong trajectory with favorable conditions.' },
  { min: 60, max: 99, tier: 'very-high', message: 'Very high weight tier; rare profile, interpret with caution and context.' }
];

const SONG_VERSES_TW8558 = {
  22: { labelZh: '二兩二', verse: '身寒骨冷苦伶仃，此命推來生乞人。碌碌巴巴無度日，終年打拱過平年。' },
  23: { labelZh: '二兩三', verse: '此命推來骨自輕，求謀作事事難成。妻兒兄弟應難許，別處他鄉作散人。' },
  24: { labelZh: '二兩四', verse: '此命推來福祿無，門庭困苦總難營。六親骨肉皆無靠，流到他鄉作老翁。' },
  25: { labelZh: '二兩五', verse: '此命推來祖業微，門庭營度似稀奇。六親骨肉如冰炭，一生勤勞自把持。' },
  26: { labelZh: '二兩六', verse: '平生衣祿苦中求，獨自經營事不休。離祖出門宜早計，晚來衣祿自無憂。' },
  27: { labelZh: '二兩七', verse: '一生作事少商量，難靠祖宗作主張。獨馬單槍空做去，早來晚歲部無長。' },
  28: { labelZh: '二兩八', verse: '一生作事似飄蓬，祖宗產業在夢中。若不過房並改姓，也當移徙兩三通。' },
  29: { labelZh: '二兩九', verse: '初年運限未曾享，縱有功名在後底。須過四旬繞可上，移居改姓始為良。' },
  30: { labelZh: '三兩', verse: '勞勞碌碌苦中求，東走西奔何日休。若使終身勤與儉，老來稍可免憂愁。' },
  31: { labelZh: '三兩一', verse: '忙忙碌碌苦中求，何日雲開見日頭。難得祖基家可立，中年衣食漸無憂。' },
  32: { labelZh: '三兩二', verse: '初年運蹇事難謀，漸有財源如水流。到得中年衣食旺，那時名利一齊來。' },
  33: { labelZh: '三兩三', verse: '早年做事事難成，百計徒勞枉費心。半世自如流水去，後來運到得黃金。' },
  34: { labelZh: '三兩四', verse: '此命福氣果如何，僧道門中衣祿多。離祖出家方得妙，終朝拜佛念彌陀。' },
  35: { labelZh: '三兩五', verse: '平生福量不周全，祖業根基覺少傳。營業生涯宜守舊，時來衣食勝從前。' },
  36: { labelZh: '三兩六', verse: '不須勞碌過平生，獨自成家福不輕。早有福星常照命，任君行去百般成。' },
  37: { labelZh: '三兩七', verse: '此命般般事不成，弟兄少力自孤成。雖然祖業須微有，來得明時去得明。' },
  38: { labelZh: '三兩八', verse: '一生骨肉最清高，早入黃門姓名標。待看看將三十六，藍袍脫去換紅袍。' },
  39: { labelZh: '三兩九', verse: '此命終身運不窮，勞勞作事盡皆空。苦心竭力成家計，到得那時在夢中。' },
  40: { labelZh: '四兩', verse: '生平衣祿是綿長，件件心中自主張。前面風霜多受過，後來必定享安康。' },
  41: { labelZh: '四兩一', verse: '此命推來事不同，為人能幹略凡庸。中年還有逍遙福，不比前年運未通。' },
  42: { labelZh: '四兩二', verse: '得寬懷處且寬懷，何用雙眉皺不開。若使中年命運濟，那時名利一齊來。' },
  43: { labelZh: '四兩三', verse: '為人心性最聰明，作事軒昂近貴人。衣祿一生天數定，不須勞碌是豐享。' },
  44: { labelZh: '四兩四', verse: '來事由天莫苦求，須知福祿勝前途。當年財帛難如意，晚景欣然便不憂。' },
  45: { labelZh: '四兩五', verse: '名利推來竟若何，前途辛苦後奔波。命中難養男與女，骨肉扶持也不多。' },
  46: { labelZh: '四兩六', verse: '東西南北盡皆空，出姓移名更覺隆。衣祿無虧天數定，中年晚景一般同。' },
  47: { labelZh: '四兩七', verse: '此命推來旺末年，妻榮子貴自怡然。平生原有滔滔福，可有財源如水源。' },
  48: { labelZh: '四兩八', verse: '幼年運道未曾享，若是蹉跎再不興。兄弟六親皆無靠，一身事業晚年成。' },
  49: { labelZh: '四兩九', verse: '此命推來福不輕，自成自立耀門庭。從來富貴人親近，使婢差奴過一生。' },
  50: { labelZh: '五兩', verse: '為名為利終日勞，中年福祿也多遭。老來是有財星照，不比前番日下高。' },
  51: { labelZh: '五兩一', verse: '一世榮華事事通，不須勞碌自享豐。弟兄叔侄皆如意，家業成時福祿宏。' },
  52: { labelZh: '五兩二', verse: '一世享通事事能，不須勞思自然能。家族欣然心皆好，家業豐享自稱心。' },
  53: { labelZh: '五兩三', verse: '此格推來氣像真，興家發達在其中。一生福祿安排家，欲是人間一富翁。' },
  54: { labelZh: '五兩四', verse: '此命推來厚且清，詩畫滿腹看功成。豐衣足食自然穩，正是人間有福人。' },
  55: { labelZh: '五兩五', verse: '走馬揚鞭爭名利，少年做事費籌謀。一朝福祿源源至，富貴榮華耀六親。' },
  56: { labelZh: '五兩六', verse: '此格推來禮義通，一生福祿用無窮。甜酸苦辣皆嘗過，財源滾滾穩且豐。' },
  57: { labelZh: '五兩七', verse: '福祿豐盈萬事全，一生榮耀顯雙親。名揚威振人欽敬，處世逍遙似遇春。' },
  58: { labelZh: '五兩八', verse: '平生福祿自然來，名利雙全福祿偕。雁塔題名為貴客，紫袍玉帶走金階。' },
  59: { labelZh: '五兩九', verse: '細推此格妙且清，必定財高禮義通。甲第之中應有分，揚鞭走馬顯威榮。' },
  60: { labelZh: '六兩', verse: '一朝金榜快題名，顯祖榮宗立大功。衣食定然原裕足，田園財帛更豐盛。' },
  61: { labelZh: '六兩一', verse: '不作朝中金榜客，定為世上一財翁。聰明天賦經書熟，名顯高科自是榮。' },
  62: { labelZh: '六兩二', verse: '此命推來福不窮，讀書必定顯親宗。紫衣金帶為卿相，富貴榮華皆可同。' },
  63: { labelZh: '六兩三', verse: '命主為官福祿長，得來富貴定非常。名題雁塔傳金榜，定中高科天下揚。' },
  64: { labelZh: '六兩四', verse: '此格威權不可擋，紫袍金帶坐高望。榮華富貴雖能及，積玉堆金滿儲倉。' },
  65: { labelZh: '六兩五', verse: '細推此命福不輕，安國安邦極品人。文紛雕梁徽富貴，威聲照耀四方聞。' },
  66: { labelZh: '六兩六', verse: '此格人間一福人，堆金積玉滿堂春。從來富貴由天定，正勿垂紳謁聖君。' },
  67: { labelZh: '六兩七', verse: '此命生來福自宏，田園家業最高隆。平生衣祿豐盈足，一世榮華萬事通。' },
  68: { labelZh: '六兩八', verse: '富貴由大莫苦求，萬金家計不須謀。十年不比前番事，祖業根基水上舟。' },
  69: { labelZh: '六兩九', verse: '君是人間前祿星，一生富貴眾人欽。縱然福祿由天定，安享榮華過一生。' },
  70: { labelZh: '七兩', verse: '此命推來福不輕，不須愁慮苦勞心。一生天定衣與祿，富貴榮華主一生。' },
  71: { labelZh: '七兩一', verse: '此命生來大不同，公侯卿相在其中。一生自有逍遙福，富貴榮華極品。' }
};

const SONG_SOURCE_TW8558 = {
  id: 'tw-8558-2011-07-news_ggu',
  name: '袁天罡先師稱骨歌（台灣版本）',
  url: 'https://8558.tw/html/2011/07/news_ggu.html',
  note: 'Source text is imported as-is from Big5 page conversion; some lines may contain historical typos in original publication.'
};

module.exports = {
  YEAR_WEIGHTS_BY_CYCLE_INDEX,
  MONTH_WEIGHTS,
  DAY_WEIGHTS,
  HOUR_WEIGHTS,
  TIER_RULES,
  SONG_VERSES_TW8558,
  SONG_SOURCE_TW8558,
  BAZI_WEIGHT_DETAIL_COM1
};
