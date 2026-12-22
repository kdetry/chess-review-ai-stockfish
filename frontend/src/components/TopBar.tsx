import React from 'react';
import { History, Plus, Sparkles, Crown, Globe } from 'lucide-react';
import { ConfigResponse, Lang } from '../types';
import { t } from '../i18n';

interface TopBarProps {
  lang: Lang;
  onLangChange: (lang: Lang) => void;
  config: ConfigResponse | null;
  hasReview: boolean;
  onNewAnalysis: () => void;
  onOpenHistory: () => void;
}

export const TopBar: React.FC<TopBarProps> = ({
  lang,
  onLangChange,
  config,
  hasReview,
  onNewAnalysis,
  onOpenHistory,
}) => {
  return (
    <header className="h-14 border-b border-[#32302b] bg-[#1b1a17]/95 backdrop-blur px-4 flex items-center justify-between gap-3 sticky top-0 z-30">
      <div className="flex items-center gap-3 min-w-0">
        <button
          onClick={onNewAnalysis}
          className="flex items-center gap-2.5 text-left group"
        >
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#81b64c] to-[#4f7e28] flex items-center justify-center shadow-md shadow-black/30">
            <Crown className="w-4 h-4 text-white" />
          </div>
          <div className="min-w-0">
            <div className="font-bold text-sm tracking-tight text-white truncate">
              {t(lang, 'appTitle')}
            </div>
            <div className="text-[10px] text-[#9c988f] flex items-center gap-1.5">
              <span
                className={`inline-block w-1.5 h-1.5 rounded-full ${
                  config?.stockfish_available ? 'bg-[#81b64c]' : 'bg-[#fa412d]'
                }`}
              />
              <span>Stockfish</span>
              <span>•</span>
              <span
                className={`flex items-center gap-0.5 ${
                  config?.gemini_enabled ? 'text-[#26c2a3]' : 'text-[#807c74]'
                }`}
              >
                <Sparkles className="w-2.5 h-2.5" />
                {config?.gemini_enabled ? 'Gemini' : 'Rule'}
              </span>
            </div>
          </div>
        </button>
      </div>

      <div className="flex items-center gap-2">
        {hasReview && (
          <button
            onClick={onNewAnalysis}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#2e2c28] hover:bg-[#3a3832] text-xs font-medium text-[#e8e6e1] transition"
          >
            <Plus className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">{t(lang, 'newAnalysis')}</span>
          </button>
        )}

        <button
          onClick={onOpenHistory}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#2e2c28] hover:bg-[#3a3832] text-xs font-medium text-[#e8e6e1] transition"
        >
          <History className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">{t(lang, 'history')}</span>
        </button>

        {/* Bilingual switch */}
        <div className="flex items-center bg-[#2b2925] border border-[#3a3731] rounded-lg p-0.5">
          <Globe className="w-3.5 h-3.5 text-[#8d897f] ml-1.5 mr-1 hidden sm:block" />
          {(['tr', 'en'] as Lang[]).map((code) => (
            <button
              key={code}
              onClick={() => onLangChange(code)}
              className={`px-2 py-1 rounded-md text-[11px] font-bold uppercase transition ${
                lang === code
                  ? 'bg-[#81b64c] text-[#141411] shadow-sm'
                  : 'text-[#a39f96] hover:text-white'
              }`}
            >
              {code}
            </button>
          ))}
        </div>
      </div>
    </header>
  );
};
