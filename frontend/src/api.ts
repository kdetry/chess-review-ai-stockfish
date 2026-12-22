import {
  AnalyzeProgress,
  ChessComGameSummary,
  CoachExplainResponse,
  ConfigResponse,
  GameReview,
  HistoryItem,
  Lang,
} from './types';

export async function fetchConfig(): Promise<ConfigResponse> {
  const res = await fetch('/api/config');
  if (!res.ok) throw new Error('Failed to load backend config');
  return res.json();
}

export async function fetchChessComGames(
  username: string,
  limit = 20
): Promise<ChessComGameSummary[]> {
  const res = await fetch(
    `/api/chesscom/${encodeURIComponent(username.trim())}/games?limit=${limit}`
  );
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || `Chess.com request failed (${res.status})`);
  }
  return res.json();
}

export async function fetchHistory(): Promise<HistoryItem[]> {
  const res = await fetch('/api/history');
  if (!res.ok) return [];
  return res.json();
}

export async function fetchReviewById(gameId: string): Promise<GameReview> {
  const res = await fetch(`/api/reviews/${encodeURIComponent(gameId)}`);
  if (!res.ok) throw new Error('Review not found');
  return res.json();
}

export async function analyzeGameStream(
  params: {
    pgn: string;
    depth: number;
    useGemini: boolean;
    lang: Lang;
    source: 'pgn' | 'chesscom';
    gameUrl?: string;
    forceRefresh?: boolean;
  },
  onProgress: (p: AnalyzeProgress) => void
): Promise<GameReview> {
  const res = await fetch('/api/analyze/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      pgn: params.pgn,
      depth: params.depth,
      use_gemini: params.useGemini,
      lang: params.lang,
      source: params.source,
      game_url: params.gameUrl,
      force_refresh: params.forceRefresh ?? false,
    }),
  });

  if (!res.ok || !res.body) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || `Analysis request failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let finalReview: GameReview | null = null;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split('\n\n');
    buffer = chunks.pop() || '';

    for (const chunk of chunks) {
      const lines = chunk.split('\n');
      let eventType = 'message';
      let dataStr = '';
      for (const line of lines) {
        if (line.startsWith('event:')) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          dataStr += line.slice(5).trim();
        }
      }
      if (!dataStr) continue;
      const parsed = JSON.parse(dataStr);
      if (eventType === 'progress') {
        onProgress(parsed as AnalyzeProgress);
      } else if (eventType === 'complete') {
        finalReview = parsed as GameReview;
      } else if (eventType === 'error') {
        throw new Error(parsed.detail || 'Analysis error');
      }
    }
  }

  if (!finalReview) {
    throw new Error('Analysis stream ended without result.');
  }
  return finalReview;
}

export async function askCoachExplain(params: {
  gameId: string;
  ply: number;
  lang: Lang;
  question?: string;
}): Promise<CoachExplainResponse> {
  const res = await fetch('/api/coach/explain', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      game_id: params.gameId,
      ply: params.ply,
      lang: params.lang,
      question: params.question || undefined,
    }),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || 'Coach request failed');
  }
  return res.json();
}

export async function downloadPlayerReportPdf(params: {
  gameId: string;
  side: 'white' | 'black';
  lang: Lang;
  playerName: string;
}): Promise<void> {
  const res = await fetch('/api/report/pdf', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      game_id: params.gameId,
      side: params.side,
      lang: params.lang,
    }),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || `PDF generation failed (${res.status})`);
  }
  const blob = await res.blob();
  const disp = res.headers.get('Content-Disposition') || '';
  const match = disp.match(/filename="([^"]+)"/);
  const safeName = params.playerName.replace(/[^a-zA-Z0-9_-]+/g, '_');
  const filename = match?.[1] || `chess-report-${safeName}-${params.side}-${params.lang}.pdf`;

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
