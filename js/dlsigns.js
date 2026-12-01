// How to show each of the 25 ASL signs the coursework network knows (js/dlpage.js, tab N.1).
// Every sign gets an animated signer (<sign-hand sign="…" lang="dl">, from js/handanim.js)
// and a short description. The animation shows the dominant hand only — the network
// also sees only that hand; for two-handed signs the text says what the other hand does.
import { WORDS } from './words.js';
import './handanim.js';

// id, emoji, label {ru,en}, how {ru,en}, twoHands, animation: hand shape, roll, other shape, place, which part of the hand goes there, movement
const D = (id, emoji, ru, en, howRu, howEn, two, hand, at, ref, move, extra = {}) => ({ id, emoji, ru, en, howRu, howEn, two, anim: { hand, ...extra }, at, ref, move });

export const DL_SIGNS = [
  D('hello', '👋', 'привет', 'hello', 'Прямая ладонь, кончики пальцев у виска. Отведите руку от головы вперёд и в сторону, как отдают честь.', 'Flat hand, fingertips at the side of your forehead. Move it out and away, like a salute.', false, 'B', 'forehead', 'tips', 'out', { roll: 25 }),
  D('bye', '🙋', 'пока', 'bye', 'Поднимите открытую ладонь к собеседнику и помашите: пальцы вместе сгибаются и разгибаются или кисть качается в стороны.', 'Raise your open hand, palm out, and wave: bend the fingers down and up together, or wave side to side.', false, 'OPEN', 'side', 'palm', 'wave'),
  D('thankyou', '🙏', 'спасибо', 'thank you', 'Кончики пальцев прямой ладони касаются подбородка, затем рука уходит вперёд и вниз, к собеседнику.', 'Fingertips of a flat hand touch your chin, then move forward and down toward the person.', false, 'B', 'chin', 'tips', 'outDown', { roll: 10 }),
  D('please', '🤲', 'пожалуйста', 'please', 'Прямая ладонь лежит на груди и описывает на ней круг.', 'Flat hand on your chest; rub a circle.', false, 'B', 'chest', 'palm', 'circle', { roll: 70 }),
  D('yes', '👍', 'да', 'yes', 'Кулак кивает вверх-вниз, как голова, которая говорит «да».', 'A fist nods up and down, like a head saying yes.', false, 'S', 'front', 'knuckles', 'nod'),
  D('no', '🙅', 'нет', 'no', 'Указательный и средний пальцы вытянуты, затем дважды смыкаются с большим пальцем, как клюв.', 'Index and middle fingers out, then snap shut onto the thumb, twice.', false, 'NO_OPEN', 'front', 'palm', 'snap', { alt: 'NO_SHUT', roll: 60 }),
  D('mom', '👩', 'мама', 'mom', 'Раскрытая ладонь, пальцы врозь. Коснитесь подбородка большим пальцем, два раза.', 'Open hand, fingers spread. Tap your thumb on your chin twice.', false, 'OPEN', 'chin', 'thumb', 'tap'),
  D('dad', '👨', 'папа', 'dad', 'Как «мама», но большой палец касается лба.', 'Like “mom”, but the thumb taps your forehead.', false, 'OPEN', 'forehead', 'thumb', 'tap'),
  D('milk', '🍼', 'молоко', 'milk', 'Кулак сжимается и разжимается несколько раз, как при дойке коровы.', 'Squeeze your hand open and shut, like milking a cow.', false, 'C', 'front', 'palm', 'squeeze', { alt: 'S' }),
  D('water', '💧', 'вода', 'water', 'Три пальца вверх (буква W). Коснитесь подбородка указательным пальцем, два раза.', 'Three fingers up (W). Tap your index finger on your chin twice.', false, 'W', 'chin', 'index', 'tap'),
  D('food', '🍎', 'еда', 'food', 'Сложите кончики пальцев щепотью и коснитесь губ, два раза.', 'Bunch your fingertips together and tap them on your lips twice.', false, 'O', 'mouth', 'tips', 'tap'),
  D('drink', '🥤', 'пить', 'drink', 'Рука держит воображаемый стакан (буква C) у рта; наклоните её к себе, будто пьёте.', 'Hold an imaginary cup (C hand) at your mouth and tip it toward you.', false, 'C', 'mouth', 'thumb', 'tap'),
  D('hungry', '😋', 'голоден', 'hungry', 'Полусогнутая ладонь (буква C) у верха груди, ладонью к себе. Проведите ею вниз, к животу.', 'C hand at the top of your chest, palm in. Move it down toward your stomach.', false, 'C', 'chest', 'palm', 'down'),
  D('thirsty', '🥵', 'хочу пить', 'thirsty', 'Кончиком указательного пальца проведите вниз по горлу, от подбородка.', 'Trace your index fingertip down your throat from the chin.', false, 'D', 'chin', 'index', 'down'),
  D('sleep', '😴', 'спать', 'sleep', 'Раскрытая ладонь перед лицом. Опустите её к подбородку, собирая пальцы в щепоть и закрывая глаза.', 'Open hand in front of your face; draw it down to your chin, closing the fingers and your eyes.', false, 'OPEN', 'eye', 'palm', 'down', { alt: 'O' }),
  D('bath', '🛁', 'купаться', 'bath', 'Кулаки с поднятыми большими пальцами (буква A) трут грудь вверх-вниз, будто вы моетесь.', 'Fists with thumbs up (A hands) rub up and down on your chest, as if washing.', true, 'A', 'chest', 'knuckles', 'nod', { roll: 20 }),
  D('potty', '🚽', 'горшок', 'potty', 'Кулак, большой палец просунут между указательным и средним (буква T). Потрясите им из стороны в сторону.', 'Make a T (thumb between index and middle finger) and shake it side to side.', false, 'T', 'front', 'knuckles', 'wave'),
  D('happy', '😊', 'радость', 'happy', 'Прямая ладонь на груди несколько раз скользит вверх, будто радость поднимается. У please — круг на месте: модель их иногда путает.', 'Flat hand brushes up your chest a few times. “Please” is a circle in place — the model sometimes mixes them up.', false, 'B', 'chest', 'palm', 'brush', { roll: 70 }),
  D('sad', '😢', 'грусть', 'sad', 'Обе раскрытые ладони перед лицом, пальцы вверх. Медленно опустите их вниз, до подбородка, — «вытянутое лицо».', 'Both open hands in front of your face, fingers up; slowly move them down to your chin.', true, 'OPEN', 'eye', 'palm', 'down'),
  D('cry', '😭', 'плакать', 'cry', 'Указательные пальцы от глаз проводят вниз по щекам, как слёзы.', 'Index fingers trace down your cheeks from your eyes, like tears.', true, 'D', 'eye', 'index', 'down'),
  D('dog', '🐶', 'собака', 'dog', 'Похлопайте ладонью по бедру и щёлкните пальцами, как подзывают собаку.', 'Pat your thigh and snap your fingers, as if calling a dog.', false, 'B', 'low', 'palm', 'tap'),
  D('cat', '🐱', 'кошка', 'cat', 'Большой и указательный пальцы колечком (буква F) у щеки; отведите руку в сторону, как будто трогаете усы.', 'F hand (thumb and index pinched) at your cheek; pull it out to the side, like whiskers.', false, 'F', 'cheek', 'index', 'out'),
  D('book', '📖', 'книга', 'book', 'Ладони сложены вместе, затем раскрываются, как книга.', 'Palms together, then open them like a book.', true, 'B', 'front', 'palm', 'out', { roll: 90 }),
  D('toy', '🧸', 'игрушка', 'toy', 'Кулаки с большим пальцем между указательным и средним (буква T) поворачиваются туда-обратно.', 'T hands twist back and forth.', true, 'T', 'front', 'knuckles', 'wave'),
  D('outside', '🌳', 'на улицу', 'outside', 'Раскрытая ладонь у головы; отводя её наружу, соберите пальцы в щепоть. Можно дважды.', 'Open hand near your head; pull it away while closing the fingers together. Often twice.', false, 'OPEN', 'side', 'palm', 'out', { alt: 'O' }),
];
export const DL_BY_ID = Object.fromEntries(DL_SIGNS.map((s) => [s.id, s]));

// Register as word signs under the pseudo-language "dl", so <sign-hand lang="dl"> can draw them.
WORDS.dl = Object.fromEntries(DL_SIGNS.map((s) => [s.id, {
  id: s.id, label: { en: s.en, es: s.en }, emoji: s.emoji, shape: null, ref: s.ref, at: ['front', 'side', 'low'].includes(s.at) && s.move !== 'tap' ? null : s.at,
  move: s.move, how: { en: s.howEn, es: s.howEn }, anim: { ...s.anim, at: s.at },
}]));

// A video of the sign from a dictionary, for anyone who wants to see a real signer
export const videoUrl = (s) => `https://www.youtube.com/results?search_query=${encodeURIComponent(`ASL sign ${s.en}`)}`;
