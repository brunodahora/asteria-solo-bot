import { useCallback, useEffect, useRef, useState } from 'react'
import type { CSSProperties, Dispatch, ReactNode, SetStateAction } from 'react'
// Fontes empacotadas no build (funcionam offline). Latin cobre o pt-BR.
import '@fontsource/orbitron/latin-700.css'
import '@fontsource/rajdhani/latin-500.css'
import '@fontsource/rajdhani/latin-600.css'
import '@fontsource/rajdhani/latin-700.css'
import './App.css'

import manualSoloUrl from './assets/manual_solo.pdf?url'

/* ==========================================================================
   DADOS DO JOGO — edite aqui
   ========================================================================== */

type Directive = 'EXTRAIR' | 'EXPANDIR' | 'EXPLORAR' | 'EXTERMINAR'

/** Cor do ícone de cada borda das cartas de Ação. */
const DIRECTIVE_COLOR: Record<Directive, { name: string; css: string }> = {
  EXTRAIR: { name: 'Azul', css: '#4d9fff' },
  EXPANDIR: { name: 'Verde', css: '#3ddc84' },
  EXPLORAR: { name: 'Roxo', css: '#b07cff' },
  EXTERMINAR: { name: 'Vermelho', css: '#ff4d4d' },
}

type AiCard = {
  id: number
  title: string
  /** Borda ativada nas cartas de Ação do Automa (Diretriz da Rodada). */
  directive: Directive
  /** Efeito adicional da carta. Vazio quando não houver. */
  effect: string
  pressure: string
  /** Esclarecimento oficial do autor das regras (opcional). */
  note?: string
}

/** Baralho de IA — Manual do Modo Solo (Modelo 3), seção 7. */
const AI_CARDS: AiCard[] = [
  {
    id: 1,
    title: 'Expansão Agressiva',
    directive: 'EXPANDIR',
    effect:
      'Se já tiver 3 Expandir na área (4 para Lyra-9), gira as novas cartas deste turno para Exterminar.',
    pressure: 'Se jogador a 1 espaço de Conflito, perde 1 recurso.',
  },
  {
    id: 2,
    title: 'Coleta Sistemática',
    directive: 'EXTRAIR',
    effect: 'Ganha +1 Energia e +1 Minério (1 vez por turno).',
    pressure: 'Se o Automa tiver < 2 recursos, ganha +1/+1.',
  },
  {
    id: 3,
    title: 'Sondagem Orbital',
    directive: 'EXPLORAR',
    effect:
      'Abre 1 Planeta além das cartas reveladas (ou manda 1 para a Reserva se já houver 3 abertos).',
    pressure: 'Se baralho de Planetas < 5 cartas, revele o topo.',
    note: 'Bordas Explorar nos planetas não abrem planeta: valem apenas pela cor e pela Força.',
  },
  {
    id: 4,
    title: 'Cerco de Combate',
    directive: 'EXTERMINAR',
    effect: 'Concede +1 de Força no planeta prioritário até o próximo Conflito ali.',
    pressure: 'Jogador descarta 1 ação OU perde 2 recursos.',
    note: 'Vale só no Planeta Prioritário, mesmo que o Automa espelhe em vários planetas.',
  },
  {
    id: 5,
    title: 'Manobra de Engenharia',
    directive: 'EXPANDIR',
    effect: '',
    pressure: 'O Automa ganha +1 de Força em todos os Conflitos neste turno.',
  },
  {
    id: 6,
    title: 'Invasão em Massa',
    directive: 'EXTERMINAR',
    effect: 'Se for o 1º marcador no planeta alvo, avança 2 espaços no lugar do avanço normal.',
    pressure: 'Jogador perde 1 Minério se tiver 3+ na trilha.',
    note: 'O planeta alvo é o Planeta Prioritário (2 espaços no total, nunca 3).',
  },
  {
    id: 7,
    title: 'Exploração Profunda',
    directive: 'EXPLORAR',
    effect: '',
    pressure:
      'Se Reserva de Planetas do Automa = 0 e houver 3 planetas abertos, ganha 1 planeta do baralho na Reserva.',
  },
  {
    id: 8,
    title: 'Mobilização Total',
    directive: 'EXTRAIR',
    effect: 'Ganha +2 no recurso mais baixo e +1 no mais alto (1 vez por turno).',
    pressure: 'Se jogador tiver > 4 cartas na mão, descarta 1.',
  },
]

type Commander = {
  id: string
  name: string
  archetype: string
  focus: string
  focusDetail?: string
  passiveRule: string
  /** A primeira decisão é sempre a Prioridade de Planeta. */
  priorityDecisions: string[]
  /** Quando a regra do Comandante substitui a Diretriz de cor da carta de IA. */
  directiveOverride?: string
  /** Conversão de Diretriz (Decisão 2); `on` limita a uma Diretriz específica. */
  conversion?: { on?: Directive; text: string }
}

/**
 * Comandantes — Manual do Modo Solo (Modelo 3), seção 6, e handoff técnico.
 * O primeiro da lista é o padrão.
 */
const COMMANDERS: Commander[] = [
  {
    id: 'generico',
    name: 'Genérico',
    archetype: 'Automa padrão',
    focus: 'Sem foco especial',
    passiveRule: 'Nenhuma regra passiva. O Automa segue apenas as cartas de IA.',
    priorityDecisions: [
      'Prioriza o planeta aberto onde o jogador está mais avançado.',
      'No Padrão, recebe +1 de Força base em Conflitos.',
    ],
  },
  {
    id: 'belico',
    name: 'Valerius Vex',
    archetype: 'Bélico',
    focus: 'Vitória Militar',
    focusDetail: 'Domina 3 planetas',
    passiveRule:
      'Sem bônus fixo por Exterminar. Sempre que virar carta do Baralho de Ação, escolhe a borda com o maior valor de Força (substitui a Diretriz; desempate: Exterminar → Expandir → Explorar → Extrair).',
    priorityDecisions: ['Prioriza o planeta aberto mais próximo de Conflito (empate: mais à esquerda).'],
    directiveOverride:
      'Valerius Vex: em cada carta de Ação revelada, use a borda de maior Força (desempate: Exterminar → Expandir → Explorar → Extrair).',
  },
  {
    id: 'cartografo',
    name: 'Kairos Solis',
    archetype: 'Cartógrafo',
    focus: 'Vitória de Exploração',
    focusDetail: '3 abertos + 3 na Reserva',
    passiveRule:
      'Começa com 1 Planeta na Reserva. Com 3 abertos e Diretriz Explorar, ganha 1 na Reserva. Se tiver 2+ na Reserva: +1 de Força em Conflitos.',
    priorityDecisions: [
      'Prioriza planeta sem marcador ou com menos cartas.',
      'Se a Diretriz for Exterminar e o planeta prioritário estiver vazio (sem marcador de ambos): converte em Explorar.',
    ],
    conversion: {
      on: 'EXTERMINAR',
      text: 'Kairos Solis: se o Planeta Prioritário estiver vazio (sem marcador de ambos), a Diretriz vira Explorar.',
    },
  },
  {
    id: 'engenheira',
    name: 'Lyra-9',
    archetype: 'Engenheira',
    focus: 'Vitória Tecnológica',
    focusDetail: '4 Expandir na área + 1 por Planeta',
    passiveRule:
      'Mantém até 4 cartas Expandir na área (e precisa de 4 para a Tecnológica). Se tiver 2+ Expandir na área: +1 de Força no total em Conflitos.',
    priorityDecisions: [
      'Prioriza planeta sem carta Expandir dele.',
      'Se a Diretriz for Extrair e tiver menos de 2 Expandir na área: converte em Expandir.',
    ],
    conversion: {
      on: 'EXTRAIR',
      text: 'Lyra-9: com menos de 2 Expandir na área, a Diretriz vira Expandir.',
    },
  },
  {
    id: 'magnata',
    name: 'Magnus Vantage',
    archetype: 'Magnata',
    focus: 'Vitória Econômica',
    focusDetail: '9 Energia / 9 Minério',
    passiveRule:
      'Começa em 4/4. Ao Extrair (Diretriz ou Coleta), ganha +1 extra do recurso mais baixo. Se tiver 6+ recursos somados: +1 de Força em Conflitos.',
    priorityDecisions: [
      'Prioriza planeta com maior valor de recursos.',
      'Se a carta de IA pedir algo impossível (ex.: Explorar sem cartas no baralho de Planetas, ou Expandir com a área cheia): converte em Extrair (borda Azul), com +2 no menor e +1 no maior recurso.',
    ],
    conversion: {
      text: 'Magnus Vantage: se a carta pedir algo impossível (ex.: Explorar sem cartas no baralho de Planetas, ou Expandir com a área cheia), a Diretriz vira Extrair, com +2 no menor e +1 no maior recurso.',
    },
  },
]

type Difficulty = {
  id: string
  name: string
  level: 1 | 2 | 3 | 4
  /** Rótulo do manual: Fácil, Normal, Difícil, Expert. */
  label: string
  /** Ajuste de regra, como no manual do modo solo. */
  description: string
  /** Quantas cartas de IA o Automa revela no turno `turn` (1, 2, 3...). */
  cardsPerTurn: (turn: number) => 1 | 2
  /** Bônus de Força do nível nos conflitos, para o Comandante escolhido. */
  conflictNote?: (commanderId: string) => string | undefined
  /** Ajuste extra na preparação da partida. */
  setupNote?: string
  /** Lembrete para o turno 1 (ex.: quando o Automa joga primeiro). */
  firstTurnNote?: string
  /** O Automa joga antes do jogador (Impossível). */
  automaFirst?: boolean
}

/** Níveis de dificuldade — Manual do Modo Solo (Modelo 3), seção 5, e handoff técnico. */
const DIFFICULTIES: Difficulty[] = [
  {
    id: 'iniciante',
    name: 'Iniciante',
    label: 'Fácil',
    level: 1,
    description:
      '1 carta de IA por turno. Sem bônus base de Força (as passivas dos Comandantes continuam valendo).',
    cardsPerTurn: () => 1,
  },
  {
    id: 'padrao',
    name: 'Padrão',
    label: 'Normal',
    level: 2,
    description:
      '1 carta de IA por turno. No modo Genérico (sem Comandante), o Automa recebe +1 de Força base em Conflitos para compensar a ausência de habilidades próprias.',
    cardsPerTurn: () => 1,
    conflictNote: (commanderId) =>
      commanderId === 'generico' ? '+1 de Força base em Conflitos.' : undefined,
  },
  {
    id: 'veterano',
    name: 'Veterano',
    label: 'Difícil',
    level: 3,
    description:
      '2 cartas de IA em turnos pares (1ª faz espelhamento, 2ª age no Planeta Prioritário) + +1 de Força fixa em Conflitos para todos.',
    cardsPerTurn: (turn) => (turn % 2 === 0 ? 2 : 1),
    conflictNote: () => '+1 de Força fixa em Conflitos para todos.',
  },
  {
    id: 'impossivel',
    name: 'Impossível',
    label: 'Expert',
    level: 4,
    description:
      '2 cartas de IA em todos os turnos, inicia com marcador no 1º espaço do planeta mais à esquerda e +1 de Força fixa em Conflitos para todos.',
    cardsPerTurn: () => 2,
    conflictNote: () => '+1 de Força fixa em Conflitos para todos.',
    setupNote: 'O marcador do Automa começa no 1º espaço da trilha do planeta mais à esquerda.',
    automaFirst: true,
    firstTurnNote:
      'O Automa joga primeiro. No turno 1 não há o que espelhar: a 1ª carta atua no planeta mais à esquerda e a 2ª no 2º planeta aberto.',
  },
]

const DEFAULT_DIFFICULTY_ID = 'padrao'

/** Ajustes de preparação de cada Comandante (além da Regra Passiva). */
const COMMANDER_SETUP: Record<string, string> = {
  cartografo: 'Comece com 1 Planeta na Reserva do Automa.',
  magnata: 'Os recursos do Automa começam em 4 Energia / 4 Minério.',
}

const LINKS = {
  github: 'https://github.com/brunodahora/asteria-solo-bot',
  /** Cole aqui o link da página do jogo no BoardGameGeek. */
  boardGameGeek: '',
}

const APP_VERSION = '2.0.0'

/* ==========================================================================
   Estado e utilidades
   ========================================================================== */

const STORAGE_KEY = 'asteria-solo-bot:v2'

type Tab = 'jogo' | 'regras' | 'creditos'
const TABS: Tab[] = ['jogo', 'regras', 'creditos']

type TurnRecord = {
  /** Número do turno do Automa (1, 2, 3...). */
  turn: number
  /** Cartas de IA reveladas neste turno, em ordem. */
  cards: number[]
  /** O baralho de IA acabou e foi reembaralhado neste turno. */
  reshuffled: boolean
}

type GameState = {
  commanderId: string
  difficultyId: string
  /** Ids das cartas que ainda estão no baralho de IA, na ordem de compra. */
  deck: number[]
  /** Turnos jogados, do mais antigo ao mais recente. */
  turns: TurnRecord[]
  /** Quantas vezes o baralho de IA foi formado (1 = baralho inicial). */
  cycle: number
  configured: boolean
}

const cardById = new Map(AI_CARDS.map((c) => [c.id, c]))
const ALL_IDS = AI_CARDS.map((c) => c.id)

function randomInt(max: number) {
  if (globalThis.crypto?.getRandomValues) {
    const buf = new Uint32Array(1)
    globalThis.crypto.getRandomValues(buf)
    return buf[0] % max
  }
  return Math.floor(Math.random() * max)
}

function shuffled(ids: number[]) {
  const out = [...ids]
  for (let i = out.length - 1; i > 0; i--) {
    const j = randomInt(i + 1)
    ;[out[i], out[j]] = [out[j], out[i]]
  }
  return out
}

function freshState(): GameState {
  return {
    commanderId: COMMANDERS[0].id,
    difficultyId: DEFAULT_DIFFICULTY_ID,
    deck: shuffled(ALL_IDS),
    turns: [],
    cycle: 1,
    configured: false,
  }
}

/**
 * Joga um turno do Automa: revela 1 ou 2 cartas (conforme a dificuldade).
 * Se o baralho acabar no meio do turno, embaralha as cartas usadas, menos as
 * que já estão em jogo neste turno. Se acabar no fim do turno, embaralha
 * todas (Fase 3 — Manutenção).
 */
function playTurn(g: GameState, difficulty: Difficulty): GameState {
  const turn = (g.turns.at(-1)?.turn ?? 0) + 1
  const count = difficulty.cardsPerTurn(turn)
  let deck = [...g.deck]
  let cycle = g.cycle
  let reshuffled = false
  const cards: number[] = []
  for (let i = 0; i < count; i++) {
    if (deck.length === 0) {
      deck = shuffled(ALL_IDS.filter((id) => !cards.includes(id)))
      cycle++
      reshuffled = true
    }
    cards.push(deck.shift()!)
  }
  if (deck.length === 0) {
    deck = shuffled(ALL_IDS)
    cycle++
    reshuffled = true
  }
  return { ...g, deck, cycle, turns: [...g.turns, { turn, cards, reshuffled }] }
}

const isIdList = (v: unknown): v is number[] =>
  Array.isArray(v) && v.every((id) => typeof id === 'number' && cardById.has(id))

/** Carrega o estado salvo; descarta se estiver inválido ou se as cartas mudaram. */
function loadState(): GameState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return freshState()
    const s = JSON.parse(raw) as Partial<GameState>
    const validDeck = isIdList(s.deck) && new Set(s.deck).size === s.deck.length
    const validTurns =
      Array.isArray(s.turns) &&
      s.turns.every(
        (t) =>
          t &&
          Number.isInteger(t.turn) &&
          isIdList(t.cards) &&
          t.cards.length > 0 &&
          t.cards.length <= 2,
      )
    if (!validDeck || !validTurns || s.deck!.length === 0) return freshState()
    return {
      commanderId: COMMANDERS.some((c) => c.id === s.commanderId)
        ? s.commanderId!
        : COMMANDERS[0].id,
      difficultyId: DIFFICULTIES.some((d) => d.id === s.difficultyId)
        ? s.difficultyId!
        : DEFAULT_DIFFICULTY_ID,
      deck: s.deck!,
      turns: s.turns!.map((t) => ({ ...t, reshuffled: t.reshuffled === true })),
      cycle: Number.isInteger(s.cycle) && s.cycle! > 0 ? s.cycle! : 1,
      configured: s.configured === true,
    }
  } catch {
    return freshState()
  }
}

function tabFromHash(): Tab {
  const h = window.location.hash.replace('#', '')
  return (TABS as string[]).includes(h) ? (h as Tab) : 'jogo'
}

const pad = (n: number) => String(n).padStart(2, '0')

/**
 * Como o jogador chegou ao foco atual. Depois de um clique, Espaço/Enter
 * continuam comprando carta em vez de reativar o último botão clicado.
 */
let lastNavigation: 'pointer' | 'keyboard' = 'pointer'
if (typeof window !== 'undefined') {
  window.addEventListener('pointerdown', () => (lastNavigation = 'pointer'), true)
  window.addEventListener(
    'keydown',
    (e) => {
      if (e.key === 'Tab' || e.key.startsWith('Arrow')) lastNavigation = 'keyboard'
    },
    true,
  )
}

/** Destaca a palavra-chave inicial ("EXPLORAR:") de uma ação. */
function ActionText({ text }: { text: string }) {
  const m = text.match(/^([A-ZÀ-Ý]{3,}):\s*(.*)$/s)
  if (!m) return <>{text}</>
  return (
    <>
      <b>{m[1]}:</b> {m[2]}
    </>
  )
}

/* ==========================================================================
   Ícones
   ========================================================================== */

function AsteriaMark({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <path d="M24 3 45 24 24 45 3 24Z" stroke="currentColor" strokeWidth="2.5" />
      <path
        d="M24 14 34 24 24 34 14 24Z"
        fill="currentColor"
        fillOpacity=".25"
        stroke="currentColor"
        strokeWidth="2"
      />
      <path
        d="M24 9v6M24 33v6M9 24h6M33 24h6"
        stroke="#3CE0FF"
        strokeWidth="2.5"
        strokeLinecap="square"
      />
    </svg>
  )
}

const icon = (d: ReactNode) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
    {d}
  </svg>
)

const Icons = {
  play: icon(<path d="M4 4h16v16H4zM9 8l7 4-7 4z" />),
  rules: icon(<path d="M5 3h11l3 3v15H5zM9 9h6M9 13h6M9 17h4" />),
  credits: icon(<path d="M12 3 4 7v6c0 4 3.5 7 8 8 4.5-1 8-4 8-8V7zM9 12l2 2 4-4" />),
  draw: icon(<path d="M7 3h10v14H7zM12 21v-4M9 19l3 3 3-3" />),
  shuffle: icon(<path d="M16 3h5v5M4 20 21 3M21 16v5h-5M15 15l6 6M4 4l5 5" />),
  gear: icon(
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1" />
    </>,
  ),
  close: icon(<path d="M5 5l14 14M19 5 5 19" />),
  chevron: icon(<path d="M6 9l6 6 6-6" />),
  github: icon(
    <path d="M9 19c-4 1.5-4-2-6-2.5m12 5v-3.5a3 3 0 0 0-1-2.4c3-.3 6-1.5 6-6.6a5 5 0 0 0-1.4-3.6 4.7 4.7 0 0 0-.1-3.5s-1.1-.4-3.6 1.3a12.3 12.3 0 0 0-6.4 0C6.1 1.4 5 1.8 5 1.8a4.7 4.7 0 0 0-.1 3.5A5 5 0 0 0 3.5 9c0 5 3 6.3 6 6.6a3 3 0 0 0-1 2.4V22" />,
  ),
  dice: icon(
    <>
      <path d="M4 4h16v16H4z" />
      <circle cx="9" cy="9" r="1" fill="currentColor" />
      <circle cx="15" cy="15" r="1" fill="currentColor" />
      <circle cx="15" cy="9" r="1" fill="currentColor" />
      <circle cx="9" cy="15" r="1" fill="currentColor" />
    </>,
  ),
}

/* ==========================================================================
   App
   ========================================================================== */

export default function App() {
  const [tab, setTab] = useState<Tab>(tabFromHash)
  const [game, setGame] = useState<GameState>(loadState)
  const [setupOpen, setSetupOpen] = useState(() => !game.configured)

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(game))
    } catch {
      /* armazenamento indisponível (ex.: modo privado) — segue sem salvar */
    }
  }, [game])

  useEffect(() => {
    const onHash = () => setTab(tabFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const goTo = (t: Tab) => {
    setTab(t)
    if (window.location.hash !== `#${t}`) {
      history.replaceState(null, '', `#${t}`)
    }
    window.scrollTo({ top: 0 })
  }

  const commander = COMMANDERS.find((c) => c.id === game.commanderId) ?? COMMANDERS[0]
  const difficulty =
    DIFFICULTIES.find((d) => d.id === game.difficultyId) ?? DIFFICULTIES[0]

  return (
    <div className="app">
      <header className="topbar" inert={setupOpen}>
        <div className="brand">
          <AsteriaMark className="brand__mark" />
          <div>
            <h1 className="brand__title">Protocolo Asteria</h1>
            <div className="brand__sub">Companheiro Solo</div>
          </div>
        </div>
        <nav className="nav" aria-label="Navegação principal">
          <NavButton tab="jogo" current={tab} onSelect={goTo} icon={Icons.play}>
            Jogo
          </NavButton>
          <NavButton tab="regras" current={tab} onSelect={goTo} icon={Icons.rules}>
            Regras do Bot
          </NavButton>
          <NavButton tab="creditos" current={tab} onSelect={goTo} icon={Icons.credits}>
            Créditos
          </NavButton>
        </nav>
      </header>

      <main className="main" inert={setupOpen}>
        {tab === 'jogo' && (
          <GamePage
            game={game}
            setGame={setGame}
            commander={commander}
            difficulty={difficulty}
            onOpenSetup={() => setSetupOpen(true)}
            shortcutsEnabled={!setupOpen}
          />
        )}
        {tab === 'regras' && <RulesPage />}
        {tab === 'creditos' && <CreditsPage />}
      </main>

      {setupOpen && (
        <SetupModal
          initialCommanderId={game.commanderId}
          initialDifficultyId={game.difficultyId}
          canCancel={game.configured}
          onCancel={() => setSetupOpen(false)}
          onConfirm={(commanderId, difficultyId, restart) => {
            setGame((g) =>
              restart || !g.configured
                ? { ...freshState(), commanderId, difficultyId, configured: true }
                : { ...g, commanderId, difficultyId },
            )
            setSetupOpen(false)
            goTo('jogo')
          }}
        />
      )}
    </div>
  )
}

function NavButton({
  tab,
  current,
  onSelect,
  icon,
  children,
}: {
  tab: Tab
  current: Tab
  onSelect: (t: Tab) => void
  icon: ReactNode
  children: ReactNode
}) {
  return (
    <button
      type="button"
      className="nav__btn"
      aria-current={tab === current ? 'page' : undefined}
      onClick={() => onSelect(tab)}
    >
      {icon}
      <span>{children}</span>
    </button>
  )
}

/* ==========================================================================
   Página: Jogo
   ========================================================================== */

function GamePage({
  game,
  setGame,
  commander,
  difficulty,
  onOpenSetup,
  shortcutsEnabled,
}: {
  game: GameState
  setGame: Dispatch<SetStateAction<GameState>>
  commander: Commander
  difficulty: Difficulty
  onOpenSetup: () => void
  shortcutsEnabled: boolean
}) {
  /** Índice em `turns` sendo exibido; null = o turno mais recente. */
  const [viewIndex, setViewIndex] = useState<number | null>(null)
  const [animKey, setAnimKey] = useState(0)

  const total = AI_CARDS.length
  const remaining = game.deck.length
  const lastIdx = game.turns.length - 1
  const shownIdx = viewIndex !== null && viewIndex <= lastIdx ? viewIndex : lastIdx
  const shown = shownIdx >= 0 ? game.turns[shownIdx] : undefined
  const isLatest = shownIdx === lastIdx
  const nextTurn = (game.turns.at(-1)?.turn ?? 0) + 1
  const nextCount = difficulty.cardsPerTurn(nextTurn)
  const drawLabel = nextCount === 2 ? 'Próximas 2 Cartas' : 'Próxima Carta'

  const draw = useCallback(() => {
    setGame((g) => playTurn(g, difficulty))
    setViewIndex(null)
    setAnimKey((k) => k + 1)
  }, [difficulty, setGame])

  const reshuffle = useCallback(() => {
    if (
      game.deck.length < AI_CARDS.length &&
      !window.confirm(
        'Reiniciar o baralho de IA? Todas as cartas voltam ao baralho e ele é embaralhado de novo. O histórico de turnos é mantido.',
      )
    ) {
      return
    }
    setGame((g) => ({ ...g, deck: shuffled(ALL_IDS), cycle: g.cycle + 1 }))
  }, [game.deck.length, setGame])

  // Se o botão focado sumir após revelar, o foco volta para o botão de compra
  // em vez de cair no <body>.
  const drawBtnRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (animKey === 0) return
    const el = document.activeElement
    if (el && el !== document.body) return
    if (document.querySelector('.modal')) return
    drawBtnRef.current?.focus({ preventScroll: true })
  }, [animKey])

  // Atalho: Espaço ou Enter joga o turno do Automa. Fica de fora quando o
  // jogador navega pelo teclado num controle, que recebe a tecla normalmente.
  useEffect(() => {
    if (!shortcutsEnabled) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== ' ' && e.key !== 'Enter') return
      if (e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return
      const el = document.activeElement
      if (el && el !== document.body) {
        if (el.matches('input, textarea, select, [contenteditable]')) return
        // Navegando por Tab: a tecla ativa o controle focado, como de costume.
        if (lastNavigation === 'keyboard') return
      }
      e.preventDefault()
      draw()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [draw, shortcutsEnabled])

  const announce =
    shown && isLatest
      ? `Turno ${shown.turn}: ${shown.cards
          .map((id) => `carta ${pad(id)}, ${cardById.get(id)!.title}`)
          .join(' e ')}.`
      : ''

  const setupNotes = [
    COMMANDER_SETUP[commander.id],
    difficulty.setupNote,
  ].filter((n): n is string => Boolean(n))

  return (
    <section className="page" aria-labelledby="game-title">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            Turno {game.turns.at(-1)?.turn ?? 0} · Baralho {game.cycle}
          </span>
          <h2 id="game-title">Painel do Automa</h2>
        </div>
        <div className="glow">
          <div className="hud mission-badge" role="group" aria-label="Missão ativa">
            <div className="mission-badge__item">
              <span className="mission-badge__label">Comandante</span>
              <span className="mission-badge__value">{commander.name}</span>
            </div>
            <span className="mission-badge__sep" />
            <div className="mission-badge__item">
              <span className="mission-badge__label">Nível</span>
              <span className="mission-badge__value">
                {difficulty.name}
                <DifficultyDots level={difficulty.level} />
              </span>
            </div>
            <button type="button" className="btn btn--ghost btn--sm" onClick={onOpenSetup}>
              {Icons.gear}
              Configurar
            </button>
          </div>
        </div>
      </div>

      <div className="play-grid">
        <div>
          <div className="hud deck-bar">
            <div className="counter">
              <span className="counter__text">
                Cartas restantes: <strong>{remaining}</strong>/{total}
              </span>
              <div className="pips" aria-hidden="true">
                {Array.from({ length: total }, (_, i) => (
                  <i key={i} className={i < total - remaining ? 'used' : undefined} />
                ))}
              </div>
            </div>
            <div className="deck-actions">
              <button ref={drawBtnRef} type="button" className="btn btn--xl" onClick={draw}>
                {Icons.draw}
                {drawLabel}
              </button>
              <button type="button" className="btn btn--danger" onClick={reshuffle}>
                {Icons.shuffle}
                Embaralhar / Reiniciar
              </button>
            </div>
          </div>

          <p className="sr-only" aria-live="polite">
            {announce}
          </p>

          <div className="stage">
            {shown ? (
              <div key={`${animKey}-${shownIdx}`} className="card-wrap is-entering">
                <TurnPhases difficulty={difficulty} commander={commander} />
                {!(shown.turn === 1 && difficulty.automaFirst) && (
                  <PriorityNote commander={commander} />
                )}
                {shown.cards.length === 2 && !(shown.turn === 1 && difficulty.automaFirst) && (
                  <p className="turn-note">
                    <b>2 cartas de IA neste turno.</b> Resolva em sequência. A 1ª faz o
                    espelhamento completo; a 2ª revela 1 carta de Ação só no Planeta Prioritário.
                    Cada carta aplica seu efeito adicional e sua Pressão.
                  </p>
                )}
                {shown.turn === 1 && difficulty.firstTurnNote && (
                  <p className="turn-note">{difficulty.firstTurnNote}</p>
                )}
                <div className="turn-cards">
                  {shown.cards.map((id, i) => {
                    const card = cardById.get(id)!
                    return (
                      <CardView
                        key={id}
                        card={card}
                        total={total}
                        turn={shown.turn}
                        position={shown.cards.length === 2 ? i + 1 : undefined}
                        isLatest={isLatest}
                        commander={commander}
                        opening={shown.turn === 1 && !!difficulty.automaFirst}
                      />
                    )
                  })}
                </div>
                {shown.reshuffled && (
                  <p className="turn-note turn-note--alert">
                    O baralho de IA acabou neste turno e foi reembaralhado (Fase 3 — Manutenção).
                  </p>
                )}
              </div>
            ) : (
              <EmptyStage
                onDraw={draw}
                drawLabel={drawLabel}
                commander={commander}
                setupNotes={setupNotes}
                automaFirst={!!difficulty.automaFirst}
              />
            )}
          </div>
        </div>

        <aside className="side">
          <div className="hud side-panel">
            <h3>
              Histórico
              <small>
                {game.turns.length} {game.turns.length === 1 ? 'turno' : 'turnos'}
              </small>
            </h3>
            {game.turns.length === 0 ? (
              <p className="muted">Nenhum turno do Automa ainda.</p>
            ) : (
              <ol className="history" reversed>
                {game.turns
                  .map((t, i) => ({ t, i }))
                  .reverse()
                  .map(({ t, i }) => (
                    <li key={t.turn}>
                      <button
                        type="button"
                        aria-current={i === shownIdx ? 'true' : undefined}
                        onClick={() => {
                          setViewIndex(i === lastIdx ? null : i)
                          setAnimKey((k) => k + 1)
                        }}
                      >
                        <span className="history__turn">T{t.turn}</span>
                        <span className="history__cards">
                          {t.cards.map((id) => (
                            <span key={id} className="history__card">
                              <span className="history__num">{pad(id)}</span>
                              <span className="history__title">{cardById.get(id)!.title}</span>
                            </span>
                          ))}
                        </span>
                        {t.reshuffled && (
                          <span className="history__flag" title="Baralho reembaralhado">
                            {Icons.shuffle}
                          </span>
                        )}
                      </button>
                    </li>
                  ))}
              </ol>
            )}
          </div>

          <div className="hud side-panel">
            <h3>
              Nível
              <small>{difficulty.name}</small>
            </h3>
            <p className="muted">{difficulty.description}</p>
          </div>

          <div className="hud side-panel">
            <h3>
              Comandante
              <small>{commander.archetype}</small>
            </h3>
            <CommanderSummary commander={commander} />
          </div>
        </aside>
      </div>
    </section>
  )
}

function DifficultyDots({ level }: { level: number }) {
  return (
    <span className="diff-dots" role="img" aria-label={`Nível ${level} de 4`}>
      {[1, 2, 3, 4].map((n) => (
        <i key={n} className={n <= level ? 'on' : undefined} />
      ))}
    </span>
  )
}

/** Resumo das 3 fases do turno do Automa (Manual do Modo Solo, seção 2). */
function TurnPhases({ difficulty, commander }: { difficulty: Difficulty; commander: Commander }) {
  const levelBonus = difficulty.conflictNote?.(commander.id)
  return (
    <ol className="phases" aria-label="Fases do turno do Automa">
      <li className="hud phase">
        <b>Fase 1 · Coleta</b>
        +1 recurso (o menor na trilha) por borda Extrair (Azul) dele em jogo e por Expandir na área dele.
      </li>
      <li className="hud phase phase--active">
        <b>Fase 2 · Diretriz e Espelho</b>
        1º Diretriz e efeito adicional. 2º Espelho: 1 carta de Ação em cada planeta aberto onde
        você baixou carta de Ação (ou no Planeta Prioritário, se não jogou), avançando 1 em cada.
        3º Pressão.
      </li>
      <li className="hud phase">
        <b>Fase 3 · Conflito</b>
        Resolva Conflitos (Militar: na hora). Expandir do Automa vão para a área dele (limite 3, ou
        4 para Lyra-9); o resto, ao descarte. Baralho de Ação ou de IA vazio: embaralhe os
        descartes. Verifique as vitórias não militares.
        {levelBonus && <em> Nível: {levelBonus}</em>}
      </li>
    </ol>
  )
}

/** Planeta Prioritário do Comandante (Decisão 1), lembrado a cada turno. */
function PriorityNote({ commander }: { commander: Commander }) {
  return (
    <p className="turn-note">
      <b>Planeta Prioritário:</b>{' '}
      {commander.priorityDecisions[0].replace(/^Prioriza o? ?/, '').replace(/ \(empate:.*\)\./, '.')}{' '}
      Empate: o planeta aberto mais à esquerda.
    </p>
  )
}

function DirectiveTag({ directive }: { directive: Directive }) {
  const color = DIRECTIVE_COLOR[directive]
  return (
    <span className="directive" style={{ '--dir': color.css } as CSSProperties}>
      <i aria-hidden="true" />
      {directive}
      <small>Borda {color.name}</small>
    </span>
  )
}

function CardView({
  card,
  total,
  turn,
  position,
  isLatest,
  commander,
  opening = false,
}: {
  card: AiCard
  total: number
  turn: number
  /** 1 ou 2 quando o turno revela 2 cartas. */
  position?: number
  isLatest: boolean
  commander: Commander
  /** Turno 1 do Impossível: o Automa joga primeiro e não há o que espelhar. */
  opening?: boolean
}) {
  const conversion =
    commander.conversion && (!commander.conversion.on || commander.conversion.on === card.directive)
      ? commander.conversion.text
      : undefined
  const role = opening
    ? position === 2
      ? '2ª carta · 2º planeta aberto'
      : '1ª carta · planeta mais à esquerda'
    : position === 1
      ? '1ª carta · espelhamento completo'
      : position === 2
        ? '2ª carta · só no Planeta Prioritário'
        : 'Protocolo Asteria · Modelo 3'
  return (
    <div className="glow--red">
      <article className="hud ai-card" aria-label={`Carta de IA ${pad(card.id)}`}>
        <header className="hud ai-card__head">
          <div className="hud ai-card__num">{pad(card.id)}</div>
          <div>
            <h3 className="ai-card__title">{card.title}</h3>
            <div className="ai-card__sub">
              Carta de IA {pad(card.id)}/{pad(total)}
            </div>
          </div>
        </header>

        <section
          className="hud ai-section ai-section--directive"
          style={{ '--dir': DIRECTIVE_COLOR[card.directive].css } as CSSProperties}
        >
          <div className="ai-section__label">
            <span className="step">1</span>Diretriz e Efeito Adicional
          </div>
          <p className="ai-section__text">
            <DirectiveTag directive={card.directive} />
          </p>
          {commander.directiveOverride && (
            <p className="ai-section__note">{commander.directiveOverride}</p>
          )}
          {conversion && <p className="ai-section__note">{conversion}</p>}
          <p className="ai-section__text">{card.effect || 'Sem efeito adicional.'}</p>
          {card.note && <p className="ai-section__note">{card.note}</p>}
        </section>

        <section className="hud ai-section">
          <div className="ai-section__label">
            <span className="step">2</span>Espelhamento
          </div>
          <p className="ai-section__text">
            {opening
              ? position === 2
                ? 'O Automa joga primeiro: revele 1 carta de Ação no 2º planeta aberto e avance 1 espaço.'
                : 'O Automa joga primeiro: revele 1 carta de Ação no planeta mais à esquerda e avance 1 espaço.'
              : position === 2
              ? 'Revele 1 carta de Ação só no Planeta Prioritário e avance 1 espaço. O espelho não se repete.'
              : 'Revele 1 carta de Ação em cada planeta aberto onde você baixou carta de Ação no seu último turno (ou 1 no Planeta Prioritário, se você não jogou) e avance 1 espaço em cada.'}
          </p>
        </section>

        <section className="hud ai-section ai-section--pressure">
          <div className="ai-section__label">
            <span className="step">3</span>Pressão · após o espelhamento
          </div>
          <p className="ai-section__text">{card.pressure}</p>
        </section>

        <footer className="ai-card__foot">
          <span>{role}</span>
          <span>{isLatest ? `Turno ${turn}` : `Turno ${turn} · revisão`}</span>
        </footer>
      </article>
    </div>
  )
}

function EmptyStage({
  onDraw,
  drawLabel,
  commander,
  setupNotes,
  automaFirst,
}: {
  onDraw: () => void
  drawLabel: string
  commander: Commander
  setupNotes: string[]
  automaFirst: boolean
}) {
  return (
    <div className="hud empty">
      <div className="empty__radar" aria-hidden="true" />
      <h3>Preparação do Automa</h3>
      <ul className="setup-list">
        <li>Abra 2 planetas no centro da mesa.</li>
        <li>Posicione os 3 marcadores de Expansão da facção oposta para o Automa.</li>
        <li>
          Carta de Recursos do Automa em 2 Energia / 2 Minério, salvo ajuste do Comandante.
        </li>
        <li>Crie ao lado a Reserva de Planetas do Automa.</li>
        <li>O Automa revela cartas do mesmo Baralho de Ação do jogo base, sem mão própria.</li>
        {setupNotes.map((n) => (
          <li key={n} className="setup-list__extra">
            {n}
          </li>
        ))}
      </ul>
      <p>
        Comandante: <b>{commander.name}</b>. O baralho de IA já está embaralhado.{' '}
        {automaFirst
          ? 'No Impossível o Automa joga primeiro: revele o turno dele antes de jogar o seu.'
          : 'O Automa espelha o seu último turno: jogue o seu turno antes de revelar o dele.'}
      </p>
      <button type="button" className="btn btn--xl" onClick={onDraw}>
        {Icons.draw}
        {drawLabel}
      </button>
      <p style={{ fontSize: '0.85rem' }}>Atalho: Espaço ou Enter</p>
    </div>
  )
}

function CommanderSummary({ commander }: { commander: Commander }) {
  return (
    <div className="commander-mini">
      <div className="commander-mini__focus">
        {commander.focus}
        {commander.focusDetail && ` (${commander.focusDetail})`}
      </div>
      <h4>Regra Passiva</h4>
      <p>{commander.passiveRule}</p>
      <h4>Decisões de Prioridade</h4>
      <ol>
        {commander.priorityDecisions.map((d) => (
          <li key={d}>
            <ActionText text={d} />
          </li>
        ))}
      </ol>
    </div>
  )
}

/* ==========================================================================
   Modal de configuração
   ========================================================================== */

function SetupModal({
  initialCommanderId,
  initialDifficultyId,
  canCancel,
  onCancel,
  onConfirm,
}: {
  initialCommanderId: string
  initialDifficultyId: string
  canCancel: boolean
  onCancel: () => void
  onConfirm: (commanderId: string, difficultyId: string, restart: boolean) => void
}) {
  const [commanderId, setCommanderId] = useState(initialCommanderId)
  const [difficultyId, setDifficultyId] = useState(initialDifficultyId)
  const dialogRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null
    dialogRef.current?.querySelector<HTMLInputElement>('input:checked')?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && canCancel) onCancel()
    }
    window.addEventListener('keydown', onKey)
    const { overflow } = document.body.style
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = overflow
      if (prev?.isConnected) prev.focus()
    }
  }, [canCancel, onCancel])

  return (
    <div
      className="modal-backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && canCancel) onCancel()
      }}
    >
      <div
        ref={dialogRef}
        className="hud modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="setup-title"
      >
        <div className="modal__head">
          <div>
            <span className="eyebrow">Preparação da missão</span>
            <h2 id="setup-title">Configurar Automa</h2>
          </div>
          {canCancel && (
            <button type="button" className="icon-btn" onClick={onCancel} aria-label="Fechar">
              {Icons.close}
            </button>
          )}
        </div>

        <fieldset className="field">
          <legend>Comandante</legend>
          <div className="options">
            {COMMANDERS.map((c) => (
              <label key={c.id} className="hud option">
                <input
                  type="radio"
                  name="commander"
                  value={c.id}
                  checked={commanderId === c.id}
                  onChange={() => setCommanderId(c.id)}
                />
                <span className="option__title">{c.name}</span>
                <span className="option__meta">{c.archetype}</span>
                <span className="option__desc">
                  {c.focus}
                  {c.focusDetail && ` (${c.focusDetail})`}
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="field">
          <legend>Nível de Dificuldade</legend>
          <div className="options">
            {DIFFICULTIES.map((d) => (
              <label key={d.id} className="hud option">
                <input
                  type="radio"
                  name="difficulty"
                  value={d.id}
                  checked={difficultyId === d.id}
                  onChange={() => setDifficultyId(d.id)}
                />
                <span className="option__title">
                  {d.name}
                  <DifficultyDots level={d.level} />
                </span>
                <span className="option__desc">{d.description}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <div className="modal__foot">
          {canCancel && (
            <button
              type="button"
              className="btn btn--ghost"
              onClick={() => onConfirm(commanderId, difficultyId, false)}
            >
              Aplicar sem reiniciar
            </button>
          )}
          <button
            type="button"
            className="btn"
            onClick={() => onConfirm(commanderId, difficultyId, true)}
          >
            {Icons.play}
            {canCancel ? 'Nova partida' : 'Iniciar partida'}
          </button>
        </div>
      </div>
    </div>
  )
}

/* ==========================================================================
   Página: Regras do Bot — Manual do Modo Solo (Protocolo Asteria)
   ========================================================================== */

function Placeholder({ children }: { children?: ReactNode }) {
  return (
    <div className="hud placeholder">
      <strong>Regras da casa</strong>
      {children ?? 'Espaço reservado: cole aqui as suas regras para esta seção.'}
    </div>
  )
}

function RuleSection({
  idx,
  title,
  defaultOpen,
  children,
}: {
  idx: number
  title: string
  defaultOpen?: boolean
  children: ReactNode
}) {
  return (
    <details className="hud rule" open={defaultOpen}>
      <summary>
        <span className="rule__idx">{pad(idx)}</span>
        <h3>{title}</h3>
        <span className="rule__chev">{Icons.chevron}</span>
      </summary>
      <div className="rule__body">{children}</div>
    </details>
  )
}

const VICTORIES = [
  {
    name: 'Vitória Militar',
    points: 3,
    how: 'Domina 3 planetas vencendo conflitos (vence imediatamente).',
  },
  {
    name: 'Vitória de Exploração',
    points: 2,
    how: 'Há 3 planetas abertos na mesa e o Automa acumula 3 planetas na Reserva.',
  },
  {
    name: 'Vitória Tecnológica',
    points: 2,
    how: 'Possui 3 cartas de Expandir na área (4 para Lyra-9) e 1 carta de Ação ativa (qualquer cor) em cada planeta aberto.',
  },
  {
    name: 'Vitória Econômica',
    points: 1,
    how: 'Alcança 9 Energia e 9 Minério (pontua apenas 1 vez por partida; ao marcar, zera ambos os marcadores).',
  },
]

/** Manual do Modo Solo (Modelo 3), seção 8: vitórias do Automa em 5.000 partidas por perfil. */
const BALANCE = [
  { commander: 'Genérico', rates: ['18,5%', '46,9%', '51,1%'] },
  { commander: 'Valerius Vex', rates: ['31,9%', '44,3%', '66,9%'] },
  { commander: 'Kairos Solis', rates: ['28,2%', '~46–48%', '65,2%'] },
  { commander: 'Lyra-9', rates: ['26,4%', '41,5%', '64,2%'] },
  { commander: 'Magnus Vantage', rates: ['31,3%', '~48–50%', '66,8%'] },
]

function RulesPage() {
  return (
    <section className="page page--narrow" aria-labelledby="rules-title">
      <div className="page-head">
        <div>
          <span className="eyebrow">Manual do Modo Solo · Modelo 3 (Ação Espelho)</span>
          <h2 id="rules-title">Regras do Bot</h2>
        </div>
        <a className="btn btn--ghost btn--sm" href={manualSoloUrl} target="_blank" rel="noreferrer">
          {Icons.rules}
          Manual em PDF
        </a>
      </div>

      <p className="rules__intro">
        No Modelo 3, o Automa <b>espelha a sua presença</b> nos planetas usando o próprio{' '}
        <b>Baralho de Ação</b> do jogo base, sem mão oculta nem pagamento de custos. A Carta de IA
        é o diretor tático da rodada: define qual <b>borda</b> das cartas será ativada (a{' '}
        <b>Diretriz</b>) e aplica um efeito de <b>Pressão</b>.
      </p>

      <div className="rules">
        <RuleSection idx={1} title="Preparação" defaultOpen>
          <p>Igual ao jogo base, com estes ajustes para o Automa:</p>
          <ol>
            <li>
              <b>Mesa base.</b> Embaralhe os baralhos de Planetas e de Ação. Abra 2 planetas no
              centro da mesa.
            </li>
            <li>
              <b>Jogador.</b> Escolha sua facção e pegue a mão inicial (3 cartas de Ação + 1 carta
              de Planeta), a Carta de Recursos em 2 Energia / 2 Minério, a Carta de Objetivo e os
              seus marcadores.
            </li>
            <li>
              <b>Automa.</b> Posicione os 3 marcadores de Expansão da facção oposta e a Carta de
              Recursos em 2/2, salvo ajuste do Comandante. Crie ao lado a{' '}
              <b>Reserva de Planetas</b>.
            </li>
            <li>
              <b>Baralho do Automa.</b> Escolha 1 Comandante (ou jogue no modo Genérico) e
              embaralhe as {AI_CARDS.length} cartas de IA. O app faz isso por você.
            </li>
          </ol>
        </RuleSection>

        <RuleSection idx={2} title="Fluxo do Turno do Automa" defaultOpen>
          <div className="flow">
            <div className="hud flow__step">
              <b>Fase 1 · Coleta</b>Recursos do Automa.
            </div>
            <div className="hud flow__step">
              <b>Fase 2 · Diretriz</b>Ação Espelho.
            </div>
            <div className="hud hud--red flow__step is-red">
              <b>Fase 3 · Conflito</b>Conflito e manutenção.
            </div>
          </div>
          <ol>
            <li>
              <b>Coleta.</b> O Automa ganha +1 recurso (priorizando o menor valor na trilha) para
              cada carta com borda Extrair (Azul) dele em jogo e para cada carta Expandir na área
              de jogo dele.
            </li>
            <li>
              <b>Diretriz e Espelhamento (Ação Espelho).</b> Toque em <b>Próxima Carta</b> (ou{' '}
              <b>Próximas 2 Cartas</b>) para revelar a carta de IA (no Veterano, 2 cartas apenas em
              turnos pares; no Impossível, 2 cartas em todos os turnos). Resolva nesta ordem:
              <ol>
                <li>
                  <b>Diretriz e efeito adicional.</b> Identifique a <b>Diretriz da Rodada</b>{' '}
                  (Extrair, Expandir, Explorar ou Exterminar) e aplique o efeito adicional da carta.
                </li>
                <li>
                  <b>Espelhamento.</b> Em cada planeta aberto onde você baixou carta de Ação no seu
                  último turno, revele 1 carta do topo do Baralho de Ação para o Automa e
                  posicione-a na borda da Diretriz (ou da regra do Comandante). Se você não jogou em
                  nenhum planeta, revele 1 carta no Planeta Prioritário. O Automa avança 1 espaço
                  em cada planeta onde revelou carta.
                </li>
                <li>
                  <b>Pressão.</b> Após o espelhamento, verifique e aplique o efeito de Pressão da
                  carta de IA, 1 vez por carta.
                </li>
              </ol>
              <ul>
                <li>
                  <b>Planeta Prioritário:</b> o planeta aberto escolhido pela Decisão 1 do
                  Comandante. No Genérico, é o planeta aberto onde você está mais avançado. Em
                  qualquer empate na escolha de planeta, use o planeta aberto mais à esquerda.
                </li>
                <li>
                  Só cartas de Ação baixadas por você em planetas abertos geram espelhamento.
                  Cartas de Planeta da mão e planetas dominados ou fechados não contam.
                </li>
                <li>
                  Ignore os custos e os textos escritos nas bordas. Use apenas a cor (tipo) da borda
                  ativada e o seu valor de Força (naves).
                </li>
                <li>
                  <b>Turnos com 2 cartas de IA:</b> resolva as duas em sequência. A 1ª faz o
                  espelhamento completo. A 2ª aplica sua Diretriz e seu efeito adicional e revela 1
                  carta de Ação só no Planeta Prioritário (o espelho não se repete). Cada carta
                  aplica sua própria Pressão uma vez.
                </li>
                <li>
                  <b>Impossível:</b> o Automa joga primeiro. No turno 1, a 1ª carta atua no
                  planeta mais à esquerda e a 2ª no 2º planeta aberto.
                </li>
              </ul>
            </li>
            <li>
              <b>Conflito e Manutenção.</b> Se os marcadores se encontrarem num planeta, resolva o
              Conflito na hora. Após o conflito, as cartas Expandir (Verde) do Automa vão para a
              área dele (até o limite de 3, ou 4 para Lyra-9) e as demais vão para o descarte
              comum. Se o Baralho de Ação ou de IA acabar, embaralhe os descartes. Ao final,
              verifique as vitórias não militares.
            </li>
          </ol>
        </RuleSection>

        <RuleSection idx={3} title="Resolução de Conflitos">
          <ul>
            <li>
              <b>Sua Força:</b> soma normal das suas cartas ativadas no planeta, mais efeitos,
              mais (opcional) 1 carta de Planeta da mão.
            </li>
            <li>
              <b>Força do Automa:</b> soma do valor real de naves das bordas ativadas nas cartas
              dele naquele planeta, mais o bônus da Diretriz, do Comandante e da dificuldade (se
              houver).
            </li>
            <li>
              <b>Blefe do Bot:</b> se houver cartas na Reserva de Planetas, o Automa descarta 1 e
              soma a força dela. Se não houver, vira e descarta o topo do Baralho de Planetas,
              somando o valor de ataque.
            </li>
            <li>
              <b>Desempate e pós-conflito:</b> no empate, vence quem iniciou o conflito. O vencedor
              domina o planeta e os dois guardam suas cartas Expandir (limite de 3 na área, ou 4
              para Lyra-9).
            </li>
          </ul>
        </RuleSection>

        <RuleSection idx={4} title="Condições de Vitória do Automa">
          <p>
            Você vence ao somar <b>3 pontos</b> na Carta de Objetivo. O Automa vence ao somar 3
            pontos combinando estes caminhos. Cada Conquista pontua apenas 1 vez. A Militar é
            imediata; as demais são verificadas ao final da Fase 3. Em empate no mesmo turno, vence
            o jogador da vez.
          </p>
          <table>
            <thead>
              <tr>
                <th>Conquista</th>
                <th>Pts</th>
                <th>Requisito para o Automa</th>
              </tr>
            </thead>
            <tbody>
              {VICTORIES.map((v) => (
                <tr key={v.name}>
                  <td>
                    <b>{v.name}</b>
                  </td>
                  <td>{v.points}</td>
                  <td>{v.how}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </RuleSection>

        <RuleSection idx={5} title="Níveis de Dificuldade">
          <table>
            <thead>
              <tr>
                <th>Nível</th>
                <th>Ajuste de regra</th>
              </tr>
            </thead>
            <tbody>
              {DIFFICULTIES.map((d) => (
                <tr key={d.id}>
                  <td>
                    <b>{d.name}</b> ({d.label})
                    <DifficultyDots level={d.level} />
                  </td>
                  <td>{d.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </RuleSection>

        <RuleSection idx={6} title="Comandantes Equiparados">
          <p>
            Os 4 Comandantes foram calibrados para a mesma faixa de dificuldade. Cada um tem um{' '}
            <b>Foco</b> (caminho de vitória), uma <b>Regra Passiva</b> sempre ativa e{' '}
            <b>Decisões de Prioridade</b>. "Na área" e "ativas" referem-se sempre às cartas
            guardadas na área de jogo do Automa.
          </p>
          <table>
            <thead>
              <tr>
                <th>Comandante</th>
                <th>Regra Passiva</th>
                <th>Decisões</th>
              </tr>
            </thead>
            <tbody>
              {COMMANDERS.filter((c) => c.id !== 'generico').map((c) => (
                <tr key={c.id}>
                  <td>
                    <b>{c.name}</b>
                    <br />
                    {c.archetype} · {c.focus}
                    {c.focusDetail && ` (${c.focusDetail})`}
                  </td>
                  <td>{c.passiveRule}</td>
                  <td>{c.priorityDecisions.join(' ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </RuleSection>

        <RuleSection idx={7} title="Baralho de IA (Diretrizes)">
          <table>
            <thead>
              <tr>
                <th>Carta de IA</th>
                <th>Efeito adicional e Pressão</th>
              </tr>
            </thead>
            <tbody>
              {AI_CARDS.map((c) => (
                <tr key={c.id}>
                  <td>
                    <b>
                      {pad(c.id)} · {c.title}
                    </b>
                    <br />
                    Borda {c.directive.charAt(0) + c.directive.slice(1).toLowerCase()} (
                    {DIRECTIVE_COLOR[c.directive].name})
                  </td>
                  <td>
                    {c.effect && `${c.effect} `}
                    <b>Pressão:</b> {c.pressure}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <ul>
            <li>
              O app revela as cartas sem repetição até o baralho acabar e então reembaralha sozinho
              (Fase 3).
            </li>
            <li>
              Se o turno pedir 2 cartas e só restar 1, o app revela a última, reembaralha as
              outras e completa o turno com uma carta diferente.
            </li>
            <li>
              <b>Embaralhar / Reiniciar</b> devolve todas as cartas ao baralho a qualquer momento.
              O histórico de turnos é mantido. Toque num turno para revê-lo.
            </li>
          </ul>
        </RuleSection>

        <RuleSection idx={8} title="Referência de Balanceamento">
          <p>
            Vitórias do Automa em simulações Monte Carlo contra um jogador atuando em todos os
            planetas abertos (5.000 partidas por perfil):
          </p>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Comandante</th>
                  <th>Iniciante (Fácil)</th>
                  <th>Padrão (Normal)*</th>
                  <th>Veterano (Difícil)</th>
                </tr>
              </thead>
              <tbody>
                {BALANCE.map((b) => (
                  <tr key={b.commander}>
                    <td>
                      <b>{b.commander}</b>
                    </td>
                    {b.rates.map((r, i) => (
                      <td key={i}>{r}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">
            * No nível Padrão, o modo Genérico recebe +1 de Força base em Conflitos para compensar
            a ausência de Comandante.
          </p>
        </RuleSection>

        <RuleSection idx={9} title="Regras da Casa">
          <Placeholder>Espaço reservado: cole aqui as suas regras da casa.</Placeholder>
        </RuleSection>
      </div>
    </section>
  )
}

/* ==========================================================================
   Página: Créditos
   ========================================================================== */

function CreditsPage() {
  return (
    <section className="page credits" aria-labelledby="credits-title">
      <div className="glow">
        <div className="hud credits__card">
          <AsteriaMark className="credits__mark" />
          <span className="eyebrow" id="credits-title">
            Créditos
          </span>
          <h2 className="credits__name">Bruno Vercelino da Hora</h2>
          <div className="credits__handle">@brunodahora</div>
          <div className="credits__roles">
            <span className="hud tag">Design do Automa</span>
            <span className="hud tag">Cartas de IA</span>
            <span className="hud tag">Desenvolvimento do App</span>
          </div>
          <div className="credits__divider" />
          <p className="credits__note">
            Modo solo não oficial (<b>Protocolo Asteria</b>) idealizado e desenvolvido por Bruno
            Vercelino da Hora (brunodahora) para o jogo de cartas <b>Asteria</b> (de Augusto
            Rocha, Glyp Games / MeepleBR). Ferramenta feita por fã, sem vínculo com a editora. Ela
            não substitui o manual do jogo.
          </p>
          <div className="credits__links">
            <a className="btn btn--ghost btn--sm" href={LINKS.github} target="_blank" rel="noreferrer">
              {Icons.github}
              GitHub
            </a>
            {LINKS.boardGameGeek ? (
              <a
                className="btn btn--ghost btn--sm"
                href={LINKS.boardGameGeek}
                target="_blank"
                rel="noreferrer"
              >
                {Icons.dice}
                BoardGameGeek
              </a>
            ) : (
              <button type="button" className="btn btn--ghost btn--sm" disabled>
                {Icons.dice}
                BoardGameGeek (em breve)
              </button>
            )}
          </div>
          <div className="credits__version">Versão {APP_VERSION} · Funciona offline</div>
        </div>
      </div>
    </section>
  )
}
