/* «Партнёр за 5 минут» — мастер кросс-маркетингового предложения.
   Vue 3 + vue-router через CDN, без сборки. API — FastAPI на том же хосте. */

const { createApp, ref, computed, onMounted, watch, reactive } = Vue;
const { createRouter, createWebHashHistory } = VueRouter;

const api = {
  async get(path) {
    const r = await fetch("/api/v1" + path);
    if (!r.ok) throw Object.assign(new Error("request failed"), { status: r.status });
    return r.json();
  },
  async post(path, body) {
    const r = await fetch("/api/v1" + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!r.ok) throw Object.assign(new Error("request failed"), { status: r.status });
    return r.json();
  },
  async patch(path, body) {
    const r = await fetch("/api/v1" + path, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!r.ok) throw Object.assign(new Error("request failed"), { status: r.status });
    return r.json();
  },
  async upload(path, file) {
    const fd = new FormData();
    fd.append("file", file);
    const r = await fetch("/api/v1" + path, { method: "POST", body: fd });
    if (!r.ok) throw Object.assign(new Error("upload failed"), { status: r.status });
  },
};

/* Пресеты оформления PDF (купон и приглашение). Каждая тема — палитра
   целиком: фон страницы, акцент и карточка, не один перекрашенный блок. */
const THEMES = [
  { id: "choco",    name: "Шоколад",        colors: ["#33200f", "#c98a3d", "#fdf4e3"] },
  { id: "graphite", name: "Графит",         colors: ["#1c2029", "#48638f", "#eef2f8"] },
  { id: "ivory",    name: "Слоновая кость", colors: ["#efe4cd", "#a9602a", "#fffdf6"] },
  { id: "forest",   name: "Лес",            colors: ["#14251b", "#35714f", "#edf5ea"] },
];
const FONTS = [
  { id: "sans",       name: "Гротеск" },
  { id: "serif",      name: "Антиква" },
  { id: "montserrat", name: "Montserrat" },
  { id: "ptsans",     name: "PT Sans" },
  { id: "ptserif",    name: "PT Serif" },
  { id: "playfair",   name: "Playfair" },
  { id: "caveat",     name: "Caveat" },
  { id: "marck",      name: "Marck Script" },
  { id: "badscript",  name: "Bad Script" },
];
const FRAMES = [
  { id: "classic", name: "Классическая" },
  { id: "ticket", name: "Купонная" },
  { id: "minimal", name: "Минимум" },
];
/* Каналы связи автора: тип задаёт подпись в письме и на карточке. */
const CONTACT_TYPES = [
  { id: "phone",    name: "Телефон" },
  { id: "telegram", name: "Telegram" },
  { id: "whatsapp", name: "WhatsApp" },
  { id: "email",    name: "E-mail" },
  { id: "vk",       name: "VK" },
  { id: "max",      name: "MAX" },
  { id: "other",    name: "Другое" },
];
/* Варианты оффера приходят от выбранной механики (offer_examples из
   каталога) — пилюли не могут противоречить механике. */

/* Выборы мастера между шагами: слаги для навигации пилюлей,
   объекты — чтобы не дёргать API повторно. */
const wizard = { fromSlug: null, toSlug: null, mechSlug: null, to: null, mechanic: null };

/* Черновик шага 4 живёт на уровне модуля: переходы назад/вперёд
   перемонтируют компонент, но введённое не теряется. Сбрасывается
   только когда пользователь меняет выбор выше по воронке. */
const draft = reactive({
  address: "", picked: null, places: null, resolved: "", selected: null,
  offer: "", couponText: "", author: "", fromBusiness: "",
  contacts: [{ type: "phone", value: "" }],
  pitch: "", pitchCustom: false,
  theme: "choco", font: "sans", frame: "classic",
});

/* Переживает перезагрузку страницы: черновик и выборы мастера лежат в
   localStorage, при старте приложения восстанавливаются обратно. */
const DRAFT_KEY = "pf_wizard_v1";
try {
  const saved = JSON.parse(localStorage.getItem(DRAFT_KEY) || "null");
  if (saved && saved.wizard) {
    Object.assign(wizard, saved.wizard);
    Object.assign(draft, saved.draft || {});
    // Черновики до списка контактов хранили одну строку — сворачиваем её
    // в первый канал, чтобы введённый контакт не пропал.
    if (saved.draft && saved.draft.contact && !saved.draft.contacts) {
      draft.contacts = [{ type: "phone", value: saved.draft.contact }];
    }
    delete draft.contact;
  }
} catch (e) { /* private mode / битые данные — начинаем с чистого листа */ }

const persistDraft = () => {
  try {
    localStorage.setItem(DRAFT_KEY, JSON.stringify({
      wizard: {
        fromSlug: wizard.fromSlug, toSlug: wizard.toSlug,
        mechSlug: wizard.mechSlug, to: wizard.to, mechanic: wizard.mechanic,
      },
      draft: JSON.parse(JSON.stringify(draft)),
    }));
  } catch (e) { /* private mode */ }
};
watch(() => [wizard.fromSlug, wizard.toSlug, wizard.mechSlug], persistDraft);
watch(draft, persistDraft, { deep: true });

/* Человекочитаемые подписи для сырых OSM-категорий. */
const CATEGORY_LABELS = {
  cafe: "кафе", restaurant: "ресторан", florist: "цветы", photo: "фотоуслуги",
  photographer: "фотограф", fitness_centre: "фитнес", yoga: "йога",
  hairdresser: "парикмахерская", beauty: "бьюти", massage: "массаж",
  spa: "спа", dentist: "стоматология", kindergarten: "детский центр",
  toys: "игрушки", clothes: "одежда", pet: "зоотовары", veterinary: "ветклиника",
  car_wash: "мойка", car_repair: "автосервис", furniture: "мебель",
  builder: "ремонт", paint: "материалы",
};
function categoryLabel(raw) {
  const value = (raw || "").split("=").pop();
  return CATEGORY_LABELS[value] || value || "бизнес";
}
/* Контакты автора → тело запроса: пустые строки не уходят на бэк. */
function payloadContacts() {
  return draft.contacts
    .filter(c => (c.value || "").trim())
    .map(c => ({ type: c.type, value: c.value.trim() }));
}
/* Подпись контакта на карточке — как display на бэке. */
function contactLabel(c) {
  const t = (CONTACT_TYPES.find(x => x.id === c.type) || {}).name;
  return ["phone", "other"].includes(c.type) || !t ? c.value : t + ": " + c.value;
}

const Loader = {
  template: `<div class="loader"><span class="spin">⏳</span><p>Загружаем…</p></div>`,
};

const ErrBox = {
  props: ["msg"],
  template: `<div class="error-box" v-if="msg">{{ msg }}</div>`,
};

/* Ссылка «назад»: в предыдущий шаг мастера по `to`, либо по истории
   браузера (для страницы предложения), с фолбэком на первый шаг. */
const BackLink = {
  props: { to: { type: String, default: null }, label: { type: String, default: "назад" } },
  setup(props) {
    const router = VueRouter.useRouter();
    const go = () => {
      if (props.to) return router.push(props.to);
      const hasBack = window.history.state && window.history.state.back;
      return hasBack ? router.back() : router.push("/");
    };
    return { go };
  },
  template: `<a class="back-link" href="#" @click.prevent="go">← {{ label }}</a>`,
};

/* Пилюли шагов — ссылки: можно вернуться назад или прыгнуть вперёд
   к уже пройденному шагу. Непройденные шаги остаются текстом. */
const StepPills = {
  props: ["active"],
  setup() {
    const href = (i) => {
      const w = wizard;
      if (i === 0) return "#/";
      if (i === 1) return w.fromSlug ? "#/fit/" + w.fromSlug : null;
      if (i === 2) return w.fromSlug && w.toSlug ? "#/mech/" + w.fromSlug + "/" + w.toSlug : null;
      if (i === 3) return w.fromSlug && w.toSlug && w.mechSlug
        ? "#/offer/" + w.fromSlug + "/" + w.toSlug + "/" + w.mechSlug : null;
      return null;
    };
    return { href };
  },
  template: `
    <div class="steps">
      <template v-for="(s, i) in ['Ваша ниша','Кому предложить','Механика','Оффер и адресат']" :key="i">
        <a v-if="href(i) && i !== active" :href="href(i)"
           :class="['step-pill', 'link', { done: i < active }]">{{ i + 1 }}. {{ s }}</a>
        <span v-else :class="['step-pill', { on: i === active, done: i < active }]">{{ i + 1 }}. {{ s }}</span>
      </template>
    </div>`,
};

/* ---------- Шаг 1: ваша ниша ---------- */
const StepNiches = {
  components: { Loader, ErrBox, StepPills },
  setup() {
    const niches = ref(null);
    const error = ref("");
    onMounted(async () => {
      try {
        niches.value = await api.get("/niches");
      } catch (e) {
        error.value = "Не удалось загрузить каталог ниш. Обновите страницу.";
      }
    });
    // Новая ниша делает выборы ниже по воронке устаревшими — сбрасываем
    // только их, черновик шага 4 (оффер, контакты, оформление) живёт.
    const pick = (n) => {
      if (wizard.fromSlug && wizard.fromSlug !== n.slug) {
        wizard.to = null; wizard.mechanic = null;
        wizard.toSlug = null; wizard.mechSlug = null;
        draft.offer = ""; draft.couponText = ""; draft.places = null; draft.selected = null;
      }
      wizard.fromSlug = n.slug;
    };
    return { niches, error, pick };
  },
  template: `
    <div class="shell">
      <div class="topbar">
        <a class="brand" href="#/">Партнёр <em>за 5 минут</em></a>
        <span class="hint">кросс-маркетинг без бюджета</span>
      </div>
      <step-pills :active="0" />
      <h2 class="page-title">Найдём партнёра рядом с вашим бизнесом</h2>
      <p class="lead">
        Соседние бизнесы делят вашу аудиторию, но не конкурируют с вами.
        Выберите свою нишу — покажем, <strong>кому и что предложить</strong>,
        и соберём готовое письмо партнёру.
      </p>
      <err-box :msg="error" />
      <loader v-if="!niches && !error" />
      <div class="grid" v-if="niches">
        <a v-for="(n, i) in niches" :key="n.slug" class="card" :style="{ '--i': i }" :href="'#/fit/' + n.slug" @click="pick(n)">
          <span class="emoji">{{ n.emoji }}</span>
          <h3>{{ n.name }}</h3>
          <span class="sub">{{ n.audience }}</span>
        </a>
      </div>
      <div class="footer-note">
        Инструмент по мотивам методики «Пять основ роста прибыли» студии
        <a href="https://world.svpanov.ru" target="_blank" rel="noopener">«Бизнес пА-новому»</a>
      </div>
    </div>`,
};

/* ---------- Шаг 2: кому предложить ---------- */
const StepPartners = {
  components: { Loader, ErrBox, StepPills, BackLink },
  props: ["from"],
  setup(props) {
    const partners = ref(null);
    const error = ref("");
    const load = async () => {
      partners.value = null;
      error.value = "";
      try {
        partners.value = await api.get(`/niches/${props.from}/partners`);
      } catch (e) {
        error.value = e.status === 404
          ? "Такой ниши нет — начните с выбора на первом шаге."
          : "Не удалось загрузить связки. Обновите страницу.";
      }
    };
    onMounted(load);
    // Router переиспользует компонент при смене параметра — перезагружаем.
    watch(() => props.from, load);
    wizard.fromSlug = props.from;
    // Другой партнёр — другая ниша поиска: список мест и механика устарели.
    const pick = (p) => {
      if (wizard.toSlug && wizard.toSlug !== p.slug) {
        wizard.mechSlug = null; wizard.mechanic = null;
        draft.places = null; draft.selected = null; draft.resolved = "";
        draft.offer = ""; draft.couponText = "";
      }
      wizard.toSlug = p.slug; wizard.to = p;
    };
    const info = ref(null);
    const showInfo = (p) => {
      info.value = { name: p.name, pct: p.measured_pct, total: p.measured_total };
    };
    return { partners, error, pick, info, showInfo };
  },
  template: `
    <div class="shell">
      <div class="topbar"><a class="brand" href="#/">Партнёр <em>за 5 минут</em></a></div>
      <div class="nav-row"><back-link to="/" label="Назад к нишам" /></div>
      <step-pills :active="1" />
      <h2 class="page-title">Кому предложить партнёрство</h2>
      <p class="lead">Эти ниши <strong>делят вашу аудиторию</strong> и не отбирают клиентов.
        Проценты — измеренное соседство: доля бизнесов, у которых такой партнёр
        в радиусе 300 м. <a class="lead-link" href="#/method">Как мы считаем →</a></p>
      <err-box :msg="error" />
      <loader v-if="!partners && !error" />
      <div class="grid" v-if="partners">
        <a v-for="(p, i) in partners" :key="p.slug" class="card partner"
           :style="{ '--i': i }" :href="'#/mech/' + from + '/' + p.slug" @click="pick(p)">
          <span class="emoji">{{ p.emoji }}</span>
          <h3>{{ p.name }}</h3>
          <span class="why">{{ p.why }}</span>
          <span v-if="p.measured_pct !== null" class="score-badge measured" role="button"
                title="Что значит этот процент — нажмите" @click.prevent.stop="showInfo(p)">
            {{ p.measured_pct }}% рядом ⓘ</span>
          <span v-else class="score-badge curated">экспертная оценка · {{ p.score }}/100</span>
        </a>
      </div>

      <div class="modal-overlay" v-if="info" @click.self="info = null">
        <div class="modal-card" role="dialog" aria-modal="true">
          <h3>Что значит «{{ info.pct }}% рядом»</h3>
          <p>По открытым картам мы посчитали, у какой доли бизнесов вашей ниши
            «{{ info.name }}» находится в радиусе 300 м — это 2–3 минуты пешком.
            Замер по двум городам, выборка {{ info.total }} бизнесов.</p>
          <p><a class="lead-link" href="#/method">Подробнее о методике →</a></p>
          <button class="btn ghost" @click="info = null">Понятно</button>
        </div>
      </div>
    </div>`,
};

/* ---------- Шаг 3: механика ---------- */
const StepMechanics = {
  components: { Loader, ErrBox, StepPills, BackLink },
  props: ["from", "to"],
  setup(props) {
    const mechanics = ref(null);
    const error = ref("");
    const load = async () => {
      mechanics.value = null;
      error.value = "";
      try {
        mechanics.value = await api.get(`/mechanics?from_slug=${props.from}&to_slug=${props.to}`);
      } catch (e) {
        error.value = e.status === 404
          ? "Для этой пары нет готовых механик — выберите другую."
          : "Не удалось загрузить механики. Обновите страницу.";
      }
    };
    onMounted(load);
    watch(() => [props.from, props.to], load);
    wizard.fromSlug = props.from; wizard.toSlug = props.to;
    // Свежий дефолт подставляем, пока пользователь оффер не редактировал.
    const pick = (m) => {
      const prev = wizard.mechanic;
      if (!prev || prev.slug !== m.slug) {
        if (!draft.offer || (prev && draft.offer === prev.default_offer)) {
          draft.offer = m.default_offer;
        }
        if (!draft.couponText || (prev && draft.couponText === defaultCoupon(prev))) {
          draft.couponText = defaultCoupon(m);
        }
      }
      wizard.mechanic = m; wizard.mechSlug = m.slug;
    };
    return { mechanics, error, pick };
  },
  template: `
    <div class="shell">
      <div class="topbar"><a class="brand" href="#/">Партнёр <em>за 5 минут</em></a></div>
      <div class="nav-row"><back-link :to="'/fit/' + from" label="Назад к партнёрам" /></div>
      <step-pills :active="2" />
      <h2 class="page-title">Как связка будет работать</h2>
      <p class="lead">Выберите механику — у каждой есть готовая схема и текст предложения.</p>
      <err-box :msg="error" />
      <loader v-if="!mechanics && !error" />
      <div class="grid" v-if="mechanics">
        <a v-for="(m, i) in mechanics" :key="m.slug" class="card mech-card"
           :style="{ '--i': i }" :href="'#/offer/' + from + '/' + to + '/' + m.slug" @click="pick(m)">
          <h3>{{ m.name }}</h3>
          <span class="sub">{{ m.description }}</span>
          <div class="how">{{ m.how_it_works }}</div>
          <div class="offer">Оффер по умолчанию: {{ m.default_offer }}</div>
        </a>
      </div>
    </div>`,
};

/* ---------- Шаг 4: адресат и оффер ---------- */
/* Купон по умолчанию зеркалит серверный фолбэк рендера:
   coupon первого парного пресета, иначе сам дефолтный оффер. */
function defaultCoupon(m) {
  if (!m) return "";
  const presets = m.offer_presets && m.offer_presets.length ? m.offer_presets : [];
  return (presets[0] && presets[0].coupon) || m.default_offer || "";
}

/* Контактные каналы из OSM-тегов → словарь для предложения. */
function placeContacts(p) {
  if (!p) return null;
  const c = {};
  for (const k of ["phone", "website", "email", "telegram", "instagram"]) {
    if (p[k]) c[k] = p[k];
  }
  return Object.keys(c).length ? c : null;
}

/* ---------- Шаг 4: адресат и оффер ---------- */
const StepOffer = {
  components: { Loader, ErrBox, StepPills, BackLink },
  props: ["from", "to", "mech"],
  setup(props) {
    wizard.fromSlug = props.from; wizard.toSlug = props.to; wizard.mechSlug = props.mech;
    if (!draft.offer && wizard.mechanic) draft.offer = wizard.mechanic.default_offer;
    if (!draft.couponText && wizard.mechanic) draft.couponText = defaultCoupon(wizard.mechanic);
    const suggestions = ref(null);
    const searching = ref(false);
    const logoFile = ref(null);
    const logoPreview = ref(null);
    const error = ref("");
    const sending = ref(false);
    const router = VueRouter.useRouter();
    let debounceTimer = null;

    const sugIndex = ref(-1);
    const fetchSuggestions = async () => {
      const q = draft.address.trim();
      if (q.length < 3 || draft.picked) return;
      try {
        const data = await api.get(`/nearby/suggest?q=${encodeURIComponent(q)}`);
        // Ответ пришёл к уже переписанному запросу — не мешать пользователю.
        if (q !== draft.address.trim()) return;
        suggestions.value = data.suggestions;
        sugIndex.value = -1;
      } catch (e) {
        suggestions.value = [];
      }
    };

    /* Стрелки ходят по подсказкам, Enter выбирает подсвеченную,
       Esc закрывает список. */
    const onSuggestKeys = (e) => {
      const list = suggestions.value;
      if (!list || !list.length) return;
      if (e.key === "ArrowDown") {
        e.preventDefault();
        sugIndex.value = Math.min(sugIndex.value + 1, list.length - 1);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        sugIndex.value = Math.max(sugIndex.value - 1, -1);
      } else if (e.key === "Enter" && sugIndex.value >= 0) {
        e.preventDefault();
        pickAddress(list[sugIndex.value]);
      } else if (e.key === "Escape") {
        suggestions.value = null;
        sugIndex.value = -1;
      }
    };

    // Подсказки после паузы в наборе; выбор адреса — только из списка.
    // Подстановка выбранного варианта сброса не требует.
    watch(() => draft.address, () => {
      if (draft.picked && draft.address === draft.picked.display) {
        suggestions.value = null;
        return;
      }
      draft.picked = null;
      draft.places = null;
      draft.resolved = "";
      clearTimeout(debounceTimer);
      if (draft.address.trim().length >= 3) {
        debounceTimer = setTimeout(fetchSuggestions, 350);
      } else {
        suggestions.value = null;
      }
    });

    const searchFailed = ref(false);
    const search = async () => {
      if (!draft.picked || searching.value) return;
      searching.value = true;
      searchFailed.value = false;
      error.value = "";
      draft.places = null;
      try {
        const data = await api.get(
          `/nearby?lat=${draft.picked.lat}&lon=${draft.picked.lon}` +
          `&display=${encodeURIComponent(draft.picked.display)}&niche_slug=${props.to}`
        );
        draft.resolved = data.resolved_address;
        draft.places = data.places;
      } catch (e) {
        error.value = "Поиск рядом временно недоступен — можно продолжить без выбора бизнеса.";
        searchFailed.value = true;
      } finally {
        searching.value = false;
      }
    };

    const pickAddress = async (s) => {
      draft.picked = s;
      draft.address = s.display;
      suggestions.value = null;
      sugIndex.value = -1;
      await search();
    };

    // Живое превью письма: пока пользователь текст не трогал, оно
    // пересобирается из текущих полей; своя правка фиксируется флагом.
    const previewPitch = async () => {
      if (draft.pitchCustom) return;
      try {
        const data = await api.post("/proposals/preview-pitch", {
          from_slug: props.from, to_slug: props.to, mechanic_slug: props.mech,
          to_business_name: draft.selected ? draft.selected.name : null,
          author_name: draft.author.trim() || null,
          from_business_name: draft.fromBusiness.trim() || null,
          contacts: payloadContacts(),
          offer_text: draft.offer,
        });
        if (!draft.pitchCustom) draft.pitch = data.pitch_text;
      } catch (e) { /* превью не получилось — шаблон всё равно соберётся на бэке */ }
    };
    const resetPitch = () => { draft.pitchCustom = false; previewPitch(); };

    let pitchTimer = null;
    watch(
      () => [draft.offer, draft.author, draft.fromBusiness,
             draft.contacts.map(c => c.type + c.value).join("|"),
             draft.selected && draft.selected.name],
      () => {
        if (draft.pitchCustom) return;
        clearTimeout(pitchTimer);
        pitchTimer = setTimeout(previewPitch, 600);
      }
    );

    // Вернулись со сменой ниши-партнёра: адрес помним, места ищем заново.
    onMounted(() => {
      if (draft.picked && draft.places === null) search();
      previewPitch();
    });

    const onLogo = (e) => {
      const file = e.target.files[0];
      logoFile.value = file || null;
      logoPreview.value = null;
      if (file) {
        const reader = new FileReader();
        reader.onload = () => { logoPreview.value = reader.result; };
        reader.readAsDataURL(file);
      }
    };

    const submit = async () => {
      if (sending.value) return;
      sending.value = true;
      error.value = "";
      try {
        const card = await api.post("/proposals", {
          from_slug: props.from,
          to_slug: props.to,
          mechanic_slug: props.mech,
          to_business_name: draft.selected ? draft.selected.name : null,
          to_business_address: draft.selected ? draft.selected.address : null,
          to_business_contacts: placeContacts(draft.selected),
          author_name: draft.author.trim() || null,
          from_business_name: draft.fromBusiness.trim() || null,
          from_business_address: draft.picked ? draft.picked.display : null,
          contacts: payloadContacts(),
          offer_text: draft.offer,
          coupon_text: draft.couponText.trim() || null,
          pitch_text: draft.pitch.trim() || null,
          theme: draft.theme,
          font: draft.font,
          frame: draft.frame,
        });
        if (logoFile.value) {
          try { await api.upload(`/proposals/${card.id}/logo`, logoFile.value); } catch (e) { /* logo is optional */ }
        }
        // Этот браузер — создатель: ключ тоже прячет кнопки и запрещает
        // respond на бэке (сам себе «принять» предложение нельзя).
        try { localStorage.setItem("pf_creator_" + card.id, card.manage_key || "1"); }
        catch (e) { /* private mode */ }
        router.push("/p/" + card.id);
      } catch (e) {
        error.value = "Не удалось создать предложение. Попробуйте ещё раз.";
        sending.value = false;
      }
    };

    /* Пресеты оффера парные: {offer, coupon} — один выбор заполняет и
       текст партнёру, и текст клиенту на купоне, они не могут разойтись.
       Пресеты приходят со связки (fit_mechanics), а не с механики. */
    const offerPresets = computed(() => {
      const m = wizard.mechanic;
      if (m && m.offer_presets && m.offer_presets.length) return m.offer_presets;
      return m && m.default_offer ? [{ offer: m.default_offer, coupon: "" }] : [];
    });
    const pickPreset = (p) => {
      draft.offer = p.offer;
      if (p.coupon) draft.couponText = p.coupon;
      else if (!draft.couponText) draft.couponText = defaultCoupon(wizard.mechanic);
    };

    return {
      draft, suggestions, searching, searchFailed, sugIndex, onSuggestKeys,
      logoPreview, error, sending, offerPresets, pickPreset,
      pickAddress, submit, categoryLabel, onLogo, placeContacts, resetPitch,
      THEMES, FONTS, FRAMES, CONTACT_TYPES,
    };
  },
  template: `
    <div class="shell">
      <div class="topbar"><a class="brand" href="#/">Партнёр <em>за 5 минут</em></a></div>
      <div class="nav-row"><back-link :to="'/mech/' + from + '/' + to" label="Назад к механикам" /></div>
      <step-pills :active="3" />
      <h2 class="page-title">Кому адресовано предложение</h2>
      <p class="lead">Ниша партнёра выбрана — теперь найдём <strong>конкретный бизнес</strong>.
        Укажите адрес вашего бизнеса: покажем подходящие заведения в радиусе 700 м,
        и вы выберете адресата. Можно пропустить — получится общее предложение по нише.</p>
      <err-box :msg="error" />

      <div class="form-block">
        <label>Адрес вашего бизнеса</label>
        <div class="addr-wrap">
          <input type="text" v-model="draft.address" autocomplete="off"
                 @keydown="onSuggestKeys"
                 placeholder="Начните вводить: Екатеринбург, Ленина 10…" />
          <div class="addr-suggest" v-if="suggestions && !draft.picked">
            <button v-for="(s, i) in suggestions" :key="i" type="button"
                    class="addr-option" :class="{ hl: i === sugIndex }"
                    @mouseenter="sugIndex = i"
                    @click="pickAddress(s)">{{ s.display }}</button>
            <div class="addr-option muted" v-if="!suggestions.length">Не нашлось — уточните город и улицу</div>
          </div>
        </div>
        <div class="field-hint">Выберите адрес из подсказок — и сразу найдём заведения рядом</div>
        <div class="search-progress" v-if="searching">
          <span class="spin">◌</span> Ищем заведения рядом по открытым картам —
          первый поиск в новой точке может занять до 20 секунд…
        </div>
        <div class="btn-row" v-if="searchFailed && !searching" style="margin-top:8px">
          <button class="btn ghost" type="button" @click="search">Повторить поиск</button>
        </div>

        <div class="places" v-if="draft.places !== null">
          <div v-if="draft.resolved" class="field-hint" style="margin-bottom:4px">Ваш адрес: {{ draft.resolved }}</div>
          <div class="field-hint" v-if="draft.places.length" style="margin-bottom:4px; font-weight:600; color:var(--ink)">Рядом с вами — выберите адресата:</div>
          <div v-if="!draft.places.length" class="place none">
            <span class="pin">🗺</span><span>Рядом ничего не нашлось — можно отправить предложение без конкретного адресата.</span>
          </div>
          <div v-for="(p, i) in draft.places" :key="i" class="place" :class="{ sel: draft.selected === p }" :style="{ '--i': i }" @click="draft.selected = p">
            <span class="pin">📍</span>
            <span>
              <span class="name">{{ p.name }}</span><br>
              <span class="meta">{{ p.address ? p.address + ' · ' + categoryLabel(p.category) : categoryLabel(p.category) }}</span>
            </span>
            <span class="dist">{{ p.distance_m }} м</span>
          </div>
          <div class="place none" :class="{ sel: draft.selected === null && draft.places.length }" @click="draft.selected = null" v-if="draft.places.length">
            <span class="pin">✉️</span><span>Без конкретного бизнеса — общее предложение по нише</span>
          </div>
        </div>
        <div class="field-hint" v-if="draft.selected && placeContacts(draft.selected)" style="margin-top:10px">
          Нашлись открытые контакты — приглашение можно будет отправить прямо с карточки:
          {{ Object.keys(placeContacts(draft.selected)).join(', ') }}
        </div>
      </div>

      <div class="form-block">
        <label>Что вы предлагаете (оффер)</label>
        <div class="pill-row" style="margin-bottom:10px" v-if="offerPresets.length">
          <button v-for="p in offerPresets" :key="p.offer" type="button"
                  class="opt-pill" :class="{ sel: draft.offer === p.offer }"
                  @click="pickPreset(p)">{{ p.offer }}</button>
        </div>
        <textarea v-model="draft.offer" placeholder="Или напишите свой вариант — цифры замените под себя"></textarea>
      </div>

      <div class="form-block">
        <label>Текст на купоне для клиента</label>
        <input type="text" v-model="draft.couponText"
               placeholder="Короткая выгода для клиента: «Скидка 15%», «Welcome drink»" />
        <div class="field-hint">Подставляется вместе с оффером выше — можно поправить вручную. Печатается на купоне, без внутренних терминов вроде «welcome-пакет».</div>
      </div>

      <div class="form-block">
        <label>О вас</label>
        <input type="text" v-model="draft.fromBusiness" placeholder="Название вашего бизнеса, например: «Ласка»" />
        <input type="text" v-model="draft.author" placeholder="Ваше имя" style="margin-top:10px" />
        <div class="contact-row" v-for="(c, i) in draft.contacts" :key="i">
          <select v-model="c.type" class="contact-type">
            <option v-for="t in CONTACT_TYPES" :key="t.id" :value="t.id">{{ t.name }}</option>
          </select>
          <input type="text" v-model="c.value" placeholder="Номер, @ник или адрес" />
          <button type="button" class="contact-del" v-if="draft.contacts.length > 1"
                  @click="draft.contacts.splice(i, 1)" title="Удалить контакт">✕</button>
        </div>
        <button type="button" class="btn ghost contact-add" v-if="draft.contacts.length < 5"
                @click="draft.contacts.push({ type: 'phone', value: '' })">+ Добавить контакт</button>
      </div>

      <div class="form-block">
        <label>Текст предложения</label>
        <textarea v-model="draft.pitch" rows="7" @input="draft.pitchCustom = true"
                  placeholder="Письмо партнёру — собрано из ваших ответов"></textarea>
        <div class="field-hint">
          {{ draft.pitchCustom ? "Ваш вариант — при желании отредактируйте под себя." : "Письмо собрано из ваших ответов и обновляется автоматически — можно править." }}
          <a href="#" v-if="draft.pitchCustom" class="lead-link" @click.prevent="resetPitch">сбросить к шаблону</a>
        </div>
      </div>

      <div class="form-block">
        <label>Логотип (необязательно)</label>
        <input type="file" accept="image/png,image/jpeg,image/webp" @change="onLogo" class="file-input" />
        <div class="field-hint">png / jpeg / webp до 2 МБ — попадёт на карточку предложения</div>
        <img v-if="logoPreview" :src="logoPreview" class="logo-preview" alt="логотип" />
      </div>

      <div class="btn-row">
        <button class="btn" @click="submit" :disabled="sending">
          {{ sending ? "Собираем…" : "Собрать предложение →" }}
        </button>
      </div>
    </div>`,
};

/* ---------- Страница методики ---------- */
const MethodPage = {
  components: { BackLink },
  template: `
    <div class="shell">
      <div class="topbar"><a class="brand" href="#/">Партнёр <em>за 5 минут</em></a></div>
      <div class="nav-row"><back-link /></div>
      <h2 class="page-title">Как мы считаем «рядом»</h2>
      <div class="form-block method">
        <p>Процент рядом с нишей — это <strong>измеренное соседство</strong>, а не
          экспертная оценка. Логика простая: партнёрская связка работает через
          пешеходный трафик, поэтому важно, чтобы бизнес-партнёр физически
          находился рядом с вами.</p>
        <h3>Что измеряем</h3>
        <p>Для каждой пары ниш считаем, у какой доли бизнесов исходной ниши есть
          бизнес-партнёр в радиусе <strong>300 метров</strong> — примерно 2–3 минуты
          пешком. Например: «у 80% салонов красоты в 300 м есть кофейня».</p>
        <h3>Откуда данные</h3>
        <p>Точки бизнесов берём из <strong>OpenStreetMap</strong> — открытой
          карты мира, которую наполняют сами предприниматели и сообщество.
          Замер ведём по двум городам (Москва и Екатеринбург) и усредняем:
          так выборка отражает и мегаполис, и типичный региональный центр.
          Данные обновляются раз в сутки.</p>
        <h3>На что влияет</h3>
        <p>Процент сортирует список партнёров: сверху — ниши, которые чаще всего
          реально стоят рядом. Он не гарантирует, что конкретный бизнес сработает —
          но отсекает связки, красивые на бумаге и пустые на местности.</p>
        <p class="muted-line">Если данных по связке нет — показываем экспертную
          оценку из нашего каталога и подписываем её отдельно.</p>
      </div>
    </div>`,
};

/* Панель оформления PDF на странице предложения — только для создателя.
   Палитра/шрифт/рамка влияют только на PDF-артефакты; веб-страница
   остаётся в общем стиле приложения. Клик сохраняет выбор на бэке и
   пересобирает превью. */
const DesignPanel = {
  props: ["card", "busy"],
  emits: ["design"],
  setup(props, { emit }) {
    const pick = (key, value) => emit("design", { [key]: value });
    return { pick, THEMES, FONTS, FRAMES };
  },
  template: `
    <div class="form-block design-panel">
      <label>Оформление PDF — купона и приглашения</label>
      <div class="preset-row">
        <span class="preset-label">Палитра</span>
        <div class="theme-row">
          <button v-for="t in THEMES" :key="t.id" type="button"
                  class="theme-swatch" :class="{ sel: card.theme === t.id }"
                  :style="{ background: 'linear-gradient(135deg, ' + t.colors[0] + ' 0 45%, ' + t.colors[1] + ' 45% 70%, ' + t.colors[2] + ' 70%)' }"
                  :title="t.name" :disabled="busy"
                  @click="pick('theme', t.id)"></button>
          <span class="field-hint" style="margin-left:8px">{{ THEMES.find(t => t.id === card.theme).name }}</span>
        </div>
      </div>
      <div class="preset-row">
        <span class="preset-label">Шрифт</span>
        <div class="pill-row">
          <button v-for="f in FONTS" :key="f.id" type="button"
                  class="opt-pill" :class="{ sel: card.font === f.id }" :disabled="busy"
                  @click="pick('font', f.id)">{{ f.name }}</button>
        </div>
      </div>
      <div class="preset-row">
        <span class="preset-label">Рамка купона</span>
        <div class="pill-row">
          <button v-for="r in FRAMES" :key="r.id" type="button"
                  class="opt-pill" :class="{ sel: card.frame === r.id }" :disabled="busy"
                  @click="pick('frame', r.id)">{{ r.name }}</button>
        </div>
      </div>
    </div>`,
};

/* ---------- Публичная страница предложения ---------- */
const ProposalPage = {
  components: { Loader, ErrBox, BackLink, DesignPanel },
  props: ["id"],
  setup(props) {
    const card = ref(null);
    const logoBroken = ref(false);
    const error = ref("");
    const toast = ref("");
    const designBusy = ref(false);
    const designVer = ref(0);
    const load = async () => {
      card.value = null;
      error.value = "";
      try {
        // Создатель передаёт свой ключ — его открытия не считаются
        // просмотрами адресата.
        const key = creatorKey();
        card.value = await api.get(
          "/proposals/" + props.id + (key ? "?creator_key=" + encodeURIComponent(key) : "")
        );
      } catch (e) {
        error.value = "Предложение не найдено — возможно, ссылка устарела.";
      }
    };
    onMounted(load);
    // Роут /p/:id переиспользует компонент — при смене id перезагружаем.
    watch(() => props.id, load);
    const link = computed(() => location.origin + "/#" + "/p/" + props.id);
    // Создателю кнопки ответа не показываем — отвечает только адресат.
    const creatorKey = () => {
      try { return localStorage.getItem("pf_creator_" + props.id); }
      catch (e) { return null; }
    };
    const isCreator = computed(() => !!creatorKey());
    const preview = ref(null); // 'coupon' | 'invitation' | null
    const togglePreview = (kind) => { preview.value = preview.value === kind ? null : kind; };
    /* Закрытие по фону — только если и mousedown, и mouseup пришлись на сам
       оверлей: при resize курсор уезжает за рамку бокса, и mouseup на фоне
       не должен захлопывать окно. */
    const backdropDown = ref(false);
    /* Кнопки «отправить приглашение» по найденным контактам партнёра:
       письмо/звонок/чат уходят с устройства самого отправителя. */
    const contactLinks = computed(() => {
      const c = card.value && card.value.to_business_contacts;
      if (!c) return [];
      const body = encodeURIComponent(
        card.value.pitch_text + "\n\n" + link.value
      );
      const subject = encodeURIComponent(
        `Партнёрство: ${card.value.from_niche} ↔ ${card.value.to_niche}`
      );
      const tg = (c.telegram || "")
        .replace(/^@/, "").replace(/^https?:\/\/(t\.me|telegram\.me)\//, "").trim();
      const ig = (c.instagram || "")
        .replace(/^@/, "").replace(/^https?:\/\/(www\.)?instagram\.com\//, "").trim();
      const site = c.website
        ? (/^https?:\/\//.test(c.website) ? c.website : "https://" + c.website)
        : null;
      const links = [];
      if (c.email) links.push({ label: `Почта · ${c.email}`, href: `mailto:${c.email}?subject=${subject}&body=${body}` });
      if (tg) links.push({ label: `Telegram · ${tg}`, href: `https://t.me/${tg}` });
      if (c.phone) links.push({ label: `Позвонить · ${c.phone}`, href: "tel:" + c.phone.replace(/[^\d+]/g, "") });
      if (site) links.push({ label: "Сайт партнёра", href: site });
      if (ig) links.push({ label: `Instagram · ${ig}`, href: `https://instagram.com/${ig}` });
      return links;
    });
    const copy = async () => {
      try {
        await navigator.clipboard.writeText(card.value.pitch_text + "\n\n" + link.value);
        toast.value = "Текст и ссылка скопированы — отправляйте партнёру";
      } catch (e) {
        toast.value = "Не удалось скопировать — выделите текст вручную";
      }
      setTimeout(() => (toast.value = ""), 2600);
    };
    const copyCode = async () => {
      try {
        await navigator.clipboard.writeText(card.value.track_code);
        toast.value = "Код скопирован — отправьте его боту командой /track";
      } catch (e) {
        toast.value = "Не удалось скопировать — выделите код вручную";
      }
      setTimeout(() => (toast.value = ""), 2600);
    };
    const respond = async (action) => {
      try {
        card.value = await api.post(`/proposals/${props.id}/respond`, { action, creator_key: creatorKey() });
        toast.value = action === "accept" ? "Ответ записан: вы приняли предложение" : "Ответ записан: предложение отклонено";
      } catch (e) {
        toast.value = e.status === 409
          ? "Ответ уже был записан ранее"
          : e.status === 403
            ? "Это ваша карточка — отвечать на неё должен адресат"
            : "Не удалось отправить ответ";
      }
      setTimeout(() => (toast.value = ""), 2600);
    };
    /* Смена оформления: PATCH на бэке, затем превью PDF пересобирается
       по новому URL (designVer в query сбрасывает кэш iframe). */
    const applyDesign = async (patch) => {
      if (designBusy.value || !card.value) return;
      designBusy.value = true;
      try {
        card.value = await api.patch(`/proposals/${props.id}`, {
          creator_key: creatorKey(),
          theme: card.value.theme,
          font: card.value.font,
          frame: card.value.frame,
          ...patch,
        });
        designVer.value += 1;
      } catch (e) {
        toast.value = "Не удалось сохранить оформление";
        setTimeout(() => (toast.value = ""), 2600);
      } finally {
        designBusy.value = false;
      }
    };
    const pdfUrl = (kind) =>
      `/api/v1/proposals/${props.id}/${kind === "coupon" ? "download" : "invitation"}` +
      `?inline=1&v=${designVer.value}`;
    return { card, logoBroken, error, toast, copy, copyCode, link, respond, contactLinks,
             contactLabel,
             isCreator, preview, togglePreview, backdropDown, applyDesign, designBusy,
             designVer, pdfUrl };
  },
  template: `
    <div class="shell">
      <div class="topbar"><a class="brand" href="#/">Партнёр <em>за 5 минут</em></a></div>
      <div class="nav-row"><back-link /></div>
      <err-box :msg="error" />
      <loader v-if="!card && !error" />
      <template v-if="card">
        <div class="themed">
          <div class="proposal-hero">
            <img v-if="card.has_logo && !logoBroken" class="logo" :src="'/api/v1/proposals/' + card.id + '/logo'" alt="логотип" @error="logoBroken = true" />
            <h1>{{ card.from_niche }} ↔ {{ card.to_niche }}</h1>
            <p class="sub" v-if="card.to_business_name">
              Адресовано: {{ card.to_business_name }}<template v-if="card.to_business_address">, {{ card.to_business_address }}</template>
            </p>
          </div>
          <div class="pitch-card">
            <div class="pair">
              <span>{{ card.mechanic_name }}</span>
            </div>
            <div class="flourish"><span>◆</span></div>
            <div class="pitch">{{ card.pitch_text }}</div>
            <div class="meta-row">
              <span v-if="card.author_name">От: {{ card.author_name }}<template v-if="card.from_business_name">, {{ card.from_business_name }}</template></span>
              <span v-for="(c, i) in card.contacts" :key="i">{{ contactLabel(c) }}</span>
              <span v-if="isCreator">Просмотров: {{ card.views }}</span>
            </div>
          </div>

          <div class="respond" v-if="card.status === 'pending' && !isCreator">
            <p class="respond-hint">Вы — адресат предложения? Ответьте одним нажатием:</p>
            <div class="btn-row" style="justify-content:center; margin-top:10px">
              <button class="btn" @click="respond('accept')">Принять</button>
              <button class="btn ghost" @click="respond('decline')">Отклонить</button>
            </div>
          </div>
          <div class="respond" v-else-if="card.status === 'pending' && isCreator">
            <p class="respond-hint">Это ваша карточка — отправьте ссылку адресату.
              Кнопки ответа видит только он. Здесь появится его ответ.</p>
          </div>
          <div class="status-badge" :class="card.status" v-else>
            {{ card.status === 'accepted' ? '✓ Партнёр принял предложение' : 'Партнёр отклонил предложение' }}
          </div>

          <template v-if="isCreator">
            <div class="share-tools">
              <img class="qr" :src="'/api/v1/proposals/' + card.id + '/qr.png'" alt="QR на предложение" />
              <div class="share-tools-btns">
                <button class="btn" @click="copy">Скопировать текст и ссылку</button>
                <div class="pdf-line">
                  <a class="btn ghost" :href="'/api/v1/proposals/' + card.id + '/download?v=' + designVer" target="_blank">Купон для клиентов (PDF)</a>
                  <button class="preview-link" @click="togglePreview('coupon')">{{ preview === 'coupon' ? 'скрыть' : 'посмотреть' }}</button>
                </div>
                <div class="pdf-line">
                  <a class="btn ghost" :href="'/api/v1/proposals/' + card.id + '/invitation?v=' + designVer" target="_blank">Приглашение партнёру (PDF)</a>
                  <button class="preview-link" @click="togglePreview('invitation')">{{ preview === 'invitation' ? 'скрыть' : 'посмотреть' }}</button>
                </div>
              </div>
            </div>
            <div class="pdf-modal" v-if="preview"
                 @mousedown.self="backdropDown = true"
                 @mouseup.self="backdropDown && (preview = null); backdropDown = false">
              <div class="pdf-modal-box" @mousedown="backdropDown = false">
                <button type="button" class="pdf-close" @click="preview = null" title="Закрыть">✕</button>
                <aside class="pdf-side">
                  <design-panel :card="card" :busy="designBusy" @design="applyDesign" />
                </aside>
                <iframe :src="pdfUrl(preview)" :key="preview + designVer"></iframe>
              </div>
            </div>
            <div class="send-contacts" v-if="contactLinks.length">
              <span class="send-hint">Открытые контакты партнёра — отправьте сразу:</span>
              <a v-for="c in contactLinks" :key="c.href" class="contact-chip"
                 :href="c.href" target="_blank" rel="noopener">{{ c.label }}</a>
            </div>
            <div class="tg-block" v-if="card.bot_url">
              <div class="tg-title">Telegram-уведомления</div>
              <p class="tg-hint">Узнавайте первым, когда партнёр откроет карточку или ответит.</p>
              <a v-if="card.bot_url" class="btn" :href="card.bot_url" target="_blank" rel="noopener">Подключить в Telegram</a>
              <div class="tg-code-row">
                <code class="tg-code">{{ card.track_code }}</code>
                <button class="btn ghost sm" @click="copyCode">Копировать код</button>
              </div>
              <p class="tg-hint tg-fallback">Или вручную: откройте бота и отправьте <code>/track {{ card.track_code }}</code></p>
            </div>
          </template>
        </div>
      </template>
      <div class="toast" v-if="toast">{{ toast }}</div>
    </div>`,
};

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: "/", component: StepNiches },
    { path: "/fit/:from", component: StepPartners, props: true },
    { path: "/mech/:from/:to", component: StepMechanics, props: true },
    { path: "/offer/:from/:to/:mech", component: StepOffer, props: true },
    { path: "/p/:id", component: ProposalPage, props: true },
    { path: "/method", component: MethodPage },
  ],
});

createApp({
  template: `
    <router-view v-slot="{ Component }">
      <transition name="page" mode="out-in">
        <component :is="Component" :key="$route.path" />
      </transition>
    </router-view>`,
}).use(router).mount("#app");
