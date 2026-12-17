<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { Gamepad2, Search, ArrowRight, ArrowUp, X, AlertCircle, LoaderCircle, Check, Info } from 'lucide-vue-next'

const API = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'
const SLOGAN_START = 'Trouve ton prochain'
const SLOGAN_ACCENT = 'jeu.'

const query = ref('')
const games = ref([])
const total = ref(0)
const selected = ref(null)
const suggestionsOpen = ref(false)
const loadingGames = ref(false)
const loadingResults = ref(false)
const results = ref(null)
const embResults = ref(null)
const embError = ref('')
const embStatus = ref(null)
const searchInput = ref(null)
const error = ref('')
const searchError = ref('')
const k = ref(6)
const searchBox = ref(null)
let requestNumber = 0

const fmt = n => (typeof n === 'number' ? `${Math.round(n * 100)} %` : '—')
const image = game => (game?.image && /^https?:\/\//.test(game.image) ? game.image : '')
const score = game => (typeof game?.score === 'number' ? Math.round(game.score * 100) : 0)
const mb = v => (typeof v === 'number' ? v.toLocaleString('fr-FR', { maximumFractionDigits: 2 }) : '—')
const kb = v => (typeof v !== 'number' ? '—' : v >= 1024 ? `${mb(v / 1024)} Mo` : `${mb(v)} Ko`)

const perfRows = computed(() => {
  const j = results.value?.metrics
  const e = embResults.value?.metrics
  const row = (label, f) => ({ label, j: j ? f(j) : '—', e: e ? f(e) : 'non disponible' })
  return [
    row('Temps de la requête', m => `${mb(m.time_ms)} ms`),
    row('Jeux comparés', m => mb(m.compared)),
    row('Pic mémoire (tracemalloc)', m => kb(m.memory?.peak_kb)),
    row("Mémoire de l'index", m => (typeof m.memory?.index_mb === 'number' ? `${mb(m.memory.index_mb)} Mo` : '—')),
    row('RSS du processus (psutil)', m => (typeof m.memory?.rss_mb === 'number' ? `${mb(m.memory.rss_mb)} Mo` : '—')),
    row('Complexité en temps', m => m.complexity?.time ?? '—'),
    row('Complexité mémoire (index)', m => m.complexity?.index_memory ?? '—'),
    row('Coût hors ligne', m => m.complexity?.offline_cost ?? '—'),
  ]
})

const displayed = computed(() => results.value?.results?.slice(0, k.value) || [])
const displayedEmb = computed(() => embResults.value?.results?.slice(0, k.value) || [])

// Jeux proposés par les deux méthodes (pour comparer les deux listes d'un coup d'œil)
const commonIds = computed(() => {
  const emb = new Set(displayedEmb.value.map(g => g.id))
  return new Set(displayed.value.filter(g => emb.has(g.id)).map(g => g.id))
})

const columns = computed(() => [
  {
    key: 'jaccard',
    title: 'Jaccard',
    sub: 'Tags en commun entre les jeux',
    ok: !!results.value,
    list: displayed.value,
    message: '',
  },
  {
    key: 'embeddings',
    title: 'Embeddings',
    sub: 'Sens des descriptions (IA)',
    ok: !!embResults.value,
    list: displayedEmb.value,
    message: embError.value,
  },
])

const embReady = computed(() => embStatus.value?.available === true)

async function searchGames() {
  const req = ++requestNumber
  loadingGames.value = true
  searchError.value = ''
  try {
    const r = await fetch(`${API}/api/games?search=${encodeURIComponent(query.value)}&limit=18`)
    if (!r.ok) throw new Error('Impossible de récupérer les jeux')
    const data = await r.json()
    if (req === requestNumber) {
      games.value = data.items || []
      total.value = data.total || 0
    }
  } catch (e) {
    if (req === requestNumber) searchError.value = 'API inaccessible. Démarre le backend FastAPI.'
  } finally {
    if (req === requestNumber) loadingGames.value = false
  }
}

let debounce
watch(query, value => {
  // La valeur vient de choose() : ne pas rouvrir la liste ni relancer une recherche.
  if (selected.value && value === selected.value.title) return
  // Le texte a été modifié à la main : l'ancien jeu choisi n'est plus valide.
  if (selected.value) { selected.value = null; results.value = null; embResults.value = null }
  suggestionsOpen.value = true
  clearTimeout(debounce)
  debounce = setTimeout(searchGames, 240)
})

function closeOnOutsideClick(e) {
  if (searchBox.value && !searchBox.value.contains(e.target)) suggestionsOpen.value = false
}
async function loadStatus() {
  try {
    const r = await fetch(`${API}/api/status`)
    if (r.ok) embStatus.value = (await r.json()).embeddings
  } catch {
    embStatus.value = null
  }
}

onMounted(() => {
  searchGames()
  loadStatus()
  document.addEventListener('click', closeOnOutsideClick)
})
onBeforeUnmount(() => document.removeEventListener('click', closeOnOutsideClick))

function choose(game) {
  selected.value = game
  query.value = game.title
  suggestionsOpen.value = false
  results.value = null
  embResults.value = null
  error.value = ''
}

function clearSelection() {
  selected.value = null
  results.value = null
  embResults.value = null
  query.value = ''
  suggestionsOpen.value = true
}

async function recommend() {
  if (!selected.value) {
    suggestionsOpen.value = true
    return
  }
  loadingResults.value = true
  error.value = ''
  results.value = null
  embResults.value = null
  embError.value = ''
  try {
    const q = `${selected.value.id}?k=${k.value}&memory=true`
    // Une requête après l'autre : le backend mesure la mémoire de chacune séparément.
    const r = await fetch(`${API}/api/recommend/jaccard/${q}`)
    if (!r.ok) throw new Error(`Erreur HTTP ${r.status}`)
    const jaccardData = await r.json()
    const re = await fetch(`${API}/api/recommend/embeddings/${q}`).catch(() => null)
    results.value = jaccardData
    if (re && re.ok) {
      embResults.value = await re.json()
    } else {
      // 503 : le backend explique pourquoi (fichier d'embeddings absent, etc.)
      embError.value = (re && (await re.json().catch(() => null))?.detail) || "Le backend n'a pas répondu pour les embeddings."
    }
    loadStatus()
    document.getElementById('recommendations')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  } catch (e) {
    error.value = `Impossible de charger les recommandations : ${e.message}`
  } finally {
    loadingResults.value = false
  }
}

function anotherGame() {
  window.scrollTo({ top: 0, behavior: 'smooth' })
  setTimeout(() => { searchInput.value?.focus(); searchInput.value?.select() }, 350)
}
</script>

<template>
  <header class="header">
    <div class="header-inner">
      <a class="brand" href="#home" aria-label="GameMatch, accueil">
        <img class="brand-logo" src="/logo.png" alt="" width="57" height="40" />
        <span class="brand-name">Game<span>Match</span></span>
      </a>
      <nav aria-label="Navigation principale">
        <a href="#home">Recherche</a>
        <a href="#recommendations">Résultats</a>
        <a href="#how">Méthodes</a>
      </nav>
    </div>
  </header>

  <main id="home">
    <!-- Recherche -->
    <section class="hero container">
      <h1>{{ SLOGAN_START }} <span>{{ SLOGAN_ACCENT }}</span></h1>
      <p class="lead">Choisis un jeu que tu adores, on te propose des jeux qui lui ressemblent.</p>

      <div class="search-card" ref="searchBox">
        <label for="game-search">Ton jeu préféré</label>

        <div class="search-field">
          <Search class="search-icon" :size="20" aria-hidden="true" />
          <input
            id="game-search"
            ref="searchInput"
            v-model="query"
            placeholder="Ex. Elden Ring, Stardew Valley, Hades…"
            autocomplete="off"
            @focus="suggestionsOpen = true"
            @keydown.enter.prevent="games.length && choose(games[0])"
            @keydown.esc="suggestionsOpen = false"
          />
          <button v-if="query" class="icon-btn" type="button" aria-label="Effacer la recherche" @click="clearSelection">
            <X :size="18" />
          </button>
        </div>

        <div v-if="suggestionsOpen && (query || searchError)" class="suggestions">
          <p v-if="loadingGames" class="suggestion-info"><LoaderCircle class="spin" :size="16" /> Recherche en cours…</p>
          <p v-else-if="searchError" class="suggestion-info error-text">{{ searchError }}</p>
          <template v-else>
            <p class="suggestion-heading">{{ total }} jeu{{ total > 1 ? 'x' : '' }} trouvé{{ total > 1 ? 's' : '' }}</p>
            <button v-for="game in games" :key="game.id" class="suggestion" type="button" @click="choose(game)">
              <img v-if="image(game)" :src="image(game)" alt="" @error="$event.target.style.display = 'none'" />
              <span class="suggestion-title">{{ game.title }}</span>
              <ArrowRight :size="15" aria-hidden="true" />
            </button>
            <p v-if="!games.length" class="suggestion-info">Aucun jeu trouvé. Essaie un autre titre.</p>
          </template>
        </div>

        <div class="search-actions">
          <p class="selection-status">
            <template v-if="selected"><Check :size="16" aria-hidden="true" /> <strong>{{ selected.title }}</strong></template>
            <template v-else>Aucun jeu sélectionné</template>
          </p>

          <label class="count-select">
            <span>Résultats</span>
            <select v-model.number="k">
              <option :value="5">5</option>
              <option :value="6">6</option>
              <option :value="10">10</option>
            </select>
          </label>

          <button class="btn" type="button" :disabled="loadingResults || !selected" @click="recommend">
            <LoaderCircle v-if="loadingResults" class="spin" :size="18" />
            {{ loadingResults ? 'Analyse en cours…' : 'Trouver des jeux similaires' }}
            <ArrowRight v-if="!loadingResults" :size="18" />
          </button>
        </div>
      </div>
    </section>

    <!-- Résultats -->
    <section id="recommendations" class="results container">
      <div class="section-head">
        <h2>Jeux similaires</h2>
        <p v-if="results">{{ displayed.length }} recommandation{{ displayed.length > 1 ? 's' : '' }}<template v-if="results.source"> à partir de <strong>{{ results.source }}</strong></template></p>
        <p v-else>Deux méthodes comparées côte à côte : les tags (Jaccard) et le sens des descriptions (embeddings).</p>
      </div>

      <p v-if="error" class="error-banner" role="alert"><AlertCircle :size="18" /> {{ error }}</p>

      <div v-if="loadingResults" class="empty">
        <LoaderCircle class="spin" :size="26" />
        <p>Calcul des similarités en cours…</p>
      </div>

      <div v-else-if="!results" class="empty">
        <Gamepad2 :size="30" aria-hidden="true" />
        <p>Choisis un jeu plus haut, puis lance la recherche.</p>
      </div>

      <template v-if="results">
        <div class="compare">
          <section v-for="col in columns" :key="col.key" class="compare-col" :aria-label="`Recommandations ${col.title}`">
            <header class="compare-head">
              <h3>{{ col.title }}</h3>
              <p>{{ col.sub }}</p>
            </header>

            <ol v-if="col.ok" class="rec-list">
              <li v-for="(game, index) in col.list" :key="game.id" class="rec-row" :class="{ shared: commonIds.has(game.id) }">
                <span class="rec-rank">{{ index + 1 }}</span>
                <div class="rec-thumb">
                  <Gamepad2 class="fallback-icon" :size="26" aria-hidden="true" />
                  <img v-if="image(game)" :src="image(game)" :alt="game.title" loading="lazy" @error="$event.target.style.display = 'none'" />
                </div>
                <div class="rec-body">
                  <h4 :title="game.title">{{ game.title }}</h4>
                  <p class="genre">{{ game.genres || 'Jeu vidéo' }}</p>
                  <div class="score">
                    <div class="score-track" role="img" :aria-label="`Similarité ${fmt(game.score)}`"><div :style="{ width: score(game) + '%' }"></div></div>
                    <span>{{ fmt(game.score) }}</span>
                  </div>
                </div>
                <span v-if="commonIds.has(game.id)" class="badge" title="Proposé par les deux méthodes">En commun</span>
              </li>
            </ol>

            <div v-else class="col-unavailable" role="status">
              <Info :size="22" aria-hidden="true" />
              <p>{{ col.message || 'Aucun résultat pour cette méthode.' }}</p>
              <p v-if="col.key === 'embeddings' && !col.message.includes('generate_embeddings')" class="hint">
                Une seule fois, dans le dossier <code>backend</code> : <code>python scripts/generate_embeddings.py</code>, puis relance l'API.
              </p>
            </div>
          </section>
        </div>

        <dl class="metrics">
          <div><dt>Jaccard</dt><dd>{{ results.metrics?.time_ms ?? '—' }} ms</dd></div>
          <div><dt>Embeddings</dt><dd>{{ embResults ? `${embResults.metrics?.time_ms ?? '—'} ms` : 'non disponible' }}</dd></div>
          <div><dt>Jeux proposés par les deux méthodes</dt><dd>{{ embResults ? `${commonIds.size} sur ${displayed.length}` : '—' }}</dd></div>
        </dl>

        <div class="perf">
          <h3 class="perf-title">Performances et complexité</h3>
          <div class="perf-scroll">
            <table>
              <thead>
                <tr><th></th><th>Jaccard</th><th>Embeddings</th></tr>
              </thead>
              <tbody>
                <tr v-for="r in perfRows" :key="r.label">
                  <td>{{ r.label }}</td>
                  <td>{{ r.j }}</td>
                  <td :class="{ muted: r.e === 'non disponible' }">{{ r.e }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-if="!embResults" class="perf-note">
            Embeddings indisponibles : lance <code>python scripts/generate_embeddings.py</code> dans le dossier backend.
          </p>
        </div>

        <div class="again">
          <button class="btn btn-ghost" type="button" @click="anotherGame">
            <ArrowUp :size="18" /> Choisir un autre jeu
          </button>
        </div>
      </template>
    </section>

    <!-- Méthodes -->
    <section id="how" class="how">
      <div class="container">
        <div class="section-head">
          <h2>Comment ça marche</h2>
          <p>Deux façons de trouver des jeux similaires, avec des résultats et des performances mesurables.</p>
        </div>

        <div class="methods">
          <article class="method">
            <p class="status live"><span></span> Disponible</p>
            <h3>Similarité de Jaccard</h3>
            <p>Compare les tags de chaque jeu et garde ceux qui en partagent le plus avec ton jeu préféré.</p>
          </article>
          <article class="method">
            <p class="status" :class="{ live: embReady }"><span></span> {{ embReady ? 'Disponible' : 'Embeddings à générer' }}</p>
            <h3>Embeddings sémantiques</h3>
            <p>Analyse le sens des descriptions avec un modèle (Sentence Transformers) pour trouver des jeux proches.</p>
          </article>
        </div>

        <p class="note">Pour chaque jeu choisi, les deux méthodes donnent chacune leur liste. Le tableau « Performances et complexité » compare leur temps, leur mémoire et leur complexité.</p>
      </div>
    </section>
  </main>

  <footer class="footer">
    <div class="container footer-inner">
      <a class="brand brand-small" href="#home" aria-label="GameMatch, retour en haut">
        <img class="brand-logo" src="/logo.png" alt="" width="34" height="24" />
        <span class="brand-name">Game<span>Match</span></span>
      </a>
      <p>Projet SAÉ 5.Real.01 · BUT 3 Informatique · Les Castors bâtisseurs</p>
      <p>Vue 3 + FastAPI</p>
    </div>
  </footer>
</template>
