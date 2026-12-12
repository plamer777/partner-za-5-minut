/* «Партнёр за 5 минут» — мастер кросс-маркетингового предложения.
   Vue 3 + vue-router через CDN, без сборки. API — FastAPI на том же хосте. */

const { createApp, ref, computed, onMounted, watch } = Vue;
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
  async upload(path, file) {
    const fd = new FormData();
    fd.append("file", file);
    const r = await fetch("/api/v1" + path, { method: "POST", body: fd });
    if (!r.ok) throw Object.assign(new Error("upload failed"), { status: r.status });
  },
};

/* Пресеты оформления карточки предложения. */
const THEMES = [
  { id: "choco", name: "Шоколад", color: "#271e14" },
  { id: "graphite", name: "Графит", color: "#20242c" },
  { id: "ivory", name: "Слоновая кость", color: "#f7f1e4" },
  { id: "forest", name: "Лес", color: "#1e2a21" },
];

/* Выборы мастера между шагами (чтобы не дёргать API повторно). */
const wizard = { from: null, to: null, mechanic: null, place: null };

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

const StepPills = {
  props: ["active", "done"],
  template: `
    <div class="steps">
      <span v-for="(s, i) in ['Ваша ниша','Кому предложить','Механика','Оффер и адресат']" :key="i"
        :class="['step-pill', { on: i === active, done: i < active }]">
        {{ i + 1 }}. {{ s }}
      </span>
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
    return { niches, error };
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
        <a v-for="(n, i) in niches" :key="n.slug" class="card" :style="{ '--i': i }" :href="'#/fit/' + n.slug">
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
    const pick = (p) => { wizard.to = p; };
    return { partners, error, pick };
  },
  template: `
    <div class="shell">
      <div class="topbar"><a class="brand" href="#/">Партнёр <em>за 5 минут</em></a></div>
      <div class="nav-row"><back-link to="/" label="Назад к нишам" /></div>
      <step-pills :active="1" />
      <h2 class="page-title">Кому предложить партнёрство</h2>
      <p class="lead">Эти ниши <strong>делят вашу аудиторию</strong> и не отбирают клиентов.
        Метрика — реальное соседство: замерено по OpenStreetMap, у какой доли бизнесов
        вашей ниши такой партнёр находится в 300 м.</p>
      <err-box :msg="error" />
      <loader v-if="!partners && !error" />
      <div class="grid" v-if="partners">
        <a v-for="(p, i) in partners" :key="p.slug" class="card partner"
           :style="{ '--i': i }" :href="'#/mech/' + from + '/' + p.slug" @click="pick(p)">
          <span class="emoji">{{ p.emoji }}</span>
          <h3>{{ p.name }}</h3>
          <span class="why">{{ p.why }}</span>
          <span v-if="p.measured_pct !== null" class="score-badge measured"
                :title="'Замер OSM: у ' + p.measured_pct + '% бизнесов вашей ниши такой партнёр в 300 м (выборка ' + p.measured_total + ')'">
            {{ p.measured_pct }}% рядом · замер OSM</span>
          <span v-else class="score-badge curated">экспертная оценка · {{ p.score }}/100</span>
        </a>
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
    const pick = (m) => { wizard.mechanic = m; };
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
const StepOffer = {
  components: { Loader, ErrBox, StepPills, BackLink },
  props: ["from", "to", "mech"],
  setup(props) {
    const address = ref("");
    const places = ref(null);
    const resolved = ref("");
    const searching = ref(false);
    const selected = ref(null);
    const offer = ref(wizard.mechanic ? wizard.mechanic.default_offer : "");
    const author = ref("");
    const fromBusiness = ref("");
    const contact = ref("");
    const theme = ref("choco");
    const logoFile = ref(null);
    const logoPreview = ref(null);
    const error = ref("");
    const sending = ref(false);
    const router = VueRouter.useRouter();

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

    const search = async () => {
      if (address.value.trim().length < 3 || searching.value) return;
      searching.value = true;
      error.value = "";
      places.value = null;
      try {
        const data = await api.get(
          `/nearby?address=${encodeURIComponent(address.value)}&niche_slug=${props.to}`
        );
        resolved.value = data.resolved_address;
        places.value = data.places;
      } catch (e) {
        error.value = e.status === 404
          ? "Адрес не нашёлся — уточните город и улицу. Можно продолжить и без конкретного адресата."
          : "Поиск рядом временно недоступен — можно продолжить без выбора бизнеса.";
        places.value = [];
      } finally {
        searching.value = false;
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
          to_business_name: selected.value ? selected.value.name : null,
          to_business_address: selected.value ? selected.value.address : null,
          author_name: author.value.trim() || null,
          from_business_name: fromBusiness.value.trim() || null,
          contact_text: contact.value.trim() || null,
          offer_text: offer.value,
          theme: theme.value,
        });
        if (logoFile.value) {
          try { await api.upload(`/proposals/${card.id}/logo`, logoFile.value); } catch (e) { /* logo is optional */ }
        }
        router.push("/p/" + card.id);
      } catch (e) {
        error.value = "Не удалось создать предложение. Попробуйте ещё раз.";
        sending.value = false;
      }
    };

    return {
      address, places, resolved, searching, selected, offer, author,
      fromBusiness, contact, theme, logoPreview, error, sending,
      search, submit, categoryLabel, onLogo, THEMES,
    };
  },
  template: `
    <div class="shell">
      <div class="topbar"><a class="brand" href="#/">Партнёр <em>за 5 минут</em></a></div>
      <div class="nav-row"><back-link :to="'/mech/' + from + '/' + to" label="Назад к механикам" /></div>
      <step-pills :active="3" />
      <h2 class="page-title">Кому адресовано предложение</h2>
      <p class="lead">Введите адрес вашего бизнеса — найдём <strong>реальные</strong> подходящие бизнесы рядом. Или пропустите и отправьте предложение «в нишу».</p>
      <err-box :msg="error" />

      <div class="form-block">
        <label>Ваш адрес</label>
        <input type="text" v-model="address" placeholder="Например: Екатеринбург, улица Ленина 10"
               @keyup.enter="search" />
        <div class="field-hint">Нажмите Enter или кнопку — поиск по OpenStreetMap</div>
        <div class="btn-row" style="margin-top:12px">
          <button class="btn ghost" @click="search" :disabled="searching">
            {{ searching ? "Ищем рядом…" : "Найти бизнесы рядом" }}
          </button>
        </div>

        <div class="places" v-if="places !== null">
          <div v-if="resolved" class="field-hint" style="margin-bottom:4px">Найден адрес: {{ resolved }}</div>
          <div v-if="!places.length" class="place none">
            <span class="pin">🗺</span><span>Рядом ничего не нашлось — можно отправить предложение без конкретного адресата.</span>
          </div>
          <div v-for="(p, i) in places" :key="i" class="place" :class="{ sel: selected === p }" :style="{ '--i': i }" @click="selected = p">
            <span class="pin">📍</span>
            <span>
              <span class="name">{{ p.name }}</span><br>
              <span class="meta">{{ p.address ? p.address + ' · ' + categoryLabel(p.category) : categoryLabel(p.category) }}</span>
            </span>
            <span class="dist">{{ p.distance_m }} м</span>
          </div>
          <div class="place none" :class="{ sel: selected === null && places.length }" @click="selected = null" v-if="places.length">
            <span class="pin">✉️</span><span>Без конкретного бизнеса — общее предложение по нише</span>
          </div>
        </div>
      </div>

      <div class="form-block">
        <label>Что вы предлагаете (оффер)</label>
        <textarea v-model="offer" placeholder="Например: скидка 10% на любую услугу"></textarea>
      </div>

      <div class="form-block">
        <label>О вас</label>
        <input type="text" v-model="fromBusiness" placeholder="Название вашего бизнеса, например: салон «Ласка»" />
        <input type="text" v-model="author" placeholder="Ваше имя" style="margin-top:10px" />
        <input type="text" v-model="contact" placeholder="Контакт для ответа: телефон или Telegram" style="margin-top:10px" />
      </div>

      <div class="form-block">
        <label>Оформление карточки</label>
        <div class="theme-row">
          <button v-for="t in THEMES" :key="t.id" type="button"
                  class="theme-swatch" :class="{ sel: theme === t.id }"
                  :style="{ background: t.color }" :title="t.name"
                  @click="theme = t.id"></button>
          <span class="field-hint" style="margin-left:8px">{{ THEMES.find(t => t.id === theme).name }}</span>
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

/* ---------- Публичная страница предложения ---------- */
const ProposalPage = {
  components: { Loader, ErrBox, BackLink },
  props: ["id"],
  setup(props) {
    const card = ref(null);
    const logoBroken = ref(false);
    const error = ref("");
    const toast = ref("");
    const load = async () => {
      card.value = null;
      error.value = "";
      try {
        card.value = await api.get("/proposals/" + props.id);
      } catch (e) {
        error.value = "Предложение не найдено — возможно, ссылка устарела.";
      }
    };
    onMounted(load);
    // Роут /p/:id переиспользует компонент — при смене id перезагружаем.
    watch(() => props.id, load);
    const link = computed(() => location.origin + "/#" + "/p/" + props.id);
    const copy = async () => {
      try {
        await navigator.clipboard.writeText(card.value.pitch_text + "\n\n" + link.value);
        toast.value = "Текст и ссылка скопированы — отправляйте партнёру";
      } catch (e) {
        toast.value = "Не удалось скопировать — выделите текст вручную";
      }
      setTimeout(() => (toast.value = ""), 2600);
    };
    const respond = async (action) => {
      try {
        card.value = await api.post(`/proposals/${props.id}/respond`, { action });
        toast.value = action === "accept" ? "Ответ записан: вы приняли предложение" : "Ответ записан: предложение отклонено";
      } catch (e) {
        toast.value = e.status === 409 ? "Ответ уже был записан ранее" : "Не удалось отправить ответ";
      }
      setTimeout(() => (toast.value = ""), 2600);
    };
    const printPage = () => window.print();
    return { card, logoBroken, error, toast, copy, link, respond, printPage };
  },
  template: `
    <div class="shell">
      <div class="topbar"><a class="brand" href="#/">Партнёр <em>за 5 минут</em></a></div>
      <div class="nav-row"><back-link /></div>
      <err-box :msg="error" />
      <loader v-if="!card && !error" />
      <template v-if="card">
        <div class="themed" :data-theme="card.theme">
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
              <span v-if="card.contact_text">{{ card.contact_text }}</span>
              <span>Просмотров: {{ card.views }}</span>
            </div>
          </div>

          <div class="respond" v-if="card.status === 'pending'">
            <p class="respond-hint">Вы — адресат предложения? Ответьте одним нажатием:</p>
            <div class="btn-row" style="justify-content:center; margin-top:10px">
              <button class="btn" @click="respond('accept')">Принять</button>
              <button class="btn ghost" @click="respond('decline')">Отклонить</button>
            </div>
          </div>
          <div class="status-badge" :class="card.status" v-else>
            {{ card.status === 'accepted' ? '✓ Партнёр принял предложение' : 'Партнёр отклонил предложение' }}
          </div>

          <div class="share-tools">
            <img class="qr" :src="'/api/v1/proposals/' + card.id + '/qr.png'" alt="QR на предложение" />
            <div class="share-tools-btns">
              <button class="btn" @click="copy">Скопировать текст и ссылку</button>
              <a class="btn ghost" :href="'/api/v1/proposals/' + card.id + '/download'" target="_blank">Купон для печати (PDF)</a>
              <button class="btn ghost" @click="printPage">Печать</button>
            </div>
          </div>
        </div>
        <div class="viral-cta">
          <h2>Хотите такое же предложение для своего бизнеса?</h2>
          <p>Подберите партнёра рядом и соберите письмо за 5 минут — бесплатно.</p>
          <a class="btn" href="#/">Собрать своё →</a>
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
