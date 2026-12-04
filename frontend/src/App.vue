<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { Gamepad2, Search, ArrowRight, X, AlertCircle, LoaderCircle, Check } from 'lucide-vue-next'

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
  if (selected.value) { selected.value = null; results.value = null }
  suggestionsOpen.value = true
  clearTimeout(debounce)
  debounce = setTimeout(searchGames, 240)
})

function closeOnOutsideClick(e) {
  if (searchBox.value && !searchBox.value.contains(e.target)) suggestionsOpen.value = false
}
onMounted(() => {
  searchGames()
  document.addEventListener('click', closeOnOutsideClick)
})
onBeforeUnmount(() => document.removeEventListener('click', closeOnOutsideClick))

function choose(game) {
  selected.value = game
  query.value = game.title
  suggestionsOpen.value = false
  results.value = null
  error.value = ''
}

function clearSelection() {
  selected.value = null
  results.value = null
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
  try {
    const q = `${selected.value.id}?k=${k.value}&memory=true`
    const [r, re] = await Promise.all([
      fetch(`${API}/api/recommend/jaccard/${q}`),
      fetch(`${API}/api/recommend/embeddings/${q}`).catch(() => null),
    ])
    if (!r.ok) throw new Error(`Erreur HTTP ${r.status}`)
    results.value = await r.json()
    embResults.value = re && re.ok ? await re.json() : null
    document.getElementById('recommendations')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  } catch (e) {
    error.value = `Impossible de charger les recommandations : ${e.message}`
  } finally {
    loadingResults.value = false
  }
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
        <p v-else>Calculé à partir des tags des jeux Steam.</p>
      </div>

      <p v-if="error" class="error-banner" role="alert"><AlertCircle :size="18" /> {{ error }}</p>

      <div v-if="loadingResults" class="empty">
        <LoaderCircle class="spin" :size="26" />
        <p>Comparaison des tags en cours…</p>
      </div>

      <div v-else-if="!results" class="empty">
        <Gamepad2 :size="30" aria-hidden="true" />
        <p>Choisis un jeu plus haut, puis lance la recherche.</p>
      </div>

      <template v-if="results">
        <div class="game-grid">
          <article v-for="(game, index) in displayed" :key="game.id" class="game-card">
            <div class="game-image">
              <Gamepad2 class="fallback-icon" :size="44" aria-hidden="true" />
              <img v-if="image(game)" :src="image(game)" :alt="game.title" loading="lazy" @error="$event.target.style.display = 'none'" />
              <span class="rank">{{ index + 1 }}</span>
            </div>
            <div class="game-info">
              <h3 :title="game.title">{{ game.title }}</h3>
              <p class="genre">{{ game.genres || 'Jeu vidéo' }}</p>
              <div class="score">
                <div class="score-track" role="img" :aria-label="`Similarité ${fmt(game.score)}`"><div :style="{ width: score(game) + '%' }"></div></div>
                <span>{{ fmt(game.score) }}</span>
              </div>
            </div>
          </article>
        </div>

        <dl class="metrics">
          <div><dt>Temps d'exécution</dt><dd>{{ results.metrics?.time_ms ?? '—' }} ms</dd></div>
          <div><dt>Jeux comparés</dt><dd>{{ results.metrics?.compared ?? '—' }}</dd></div>
          <div><dt>Algorithme</dt><dd>Jaccard</dd></div>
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
            <p class="status"><span></span> Bientôt disponible</p>
            <h3>Embeddings sémantiques</h3>
            <p>Analyse le sens des descriptions avec un modèle (Sentence Transformers) pour trouver des jeux proches.</p>
          </article>
        </div>

        <p class="note">Le tableau comparatif complet (temps, mémoire, énergie) sera disponible quand les deux méthodes seront intégrées.</p>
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
