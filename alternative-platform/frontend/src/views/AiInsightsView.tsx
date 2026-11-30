import React from 'react';
import { Sparkles } from 'lucide-react';
import { SectionShell } from '../components/SectionShell';
import { Breadcrumbs } from '../components/Breadcrumbs';
import { NavigationSection } from '../types';

interface AiInsightsViewProps {
  onNavigate: (section: NavigationSection) => void;
  embedded?: boolean;
}

export const AiInsightsView: React.FC<AiInsightsViewProps> = ({ onNavigate, embedded = false }) => (
  <div>
    {!embedded && (
      <Breadcrumbs
        items={[{ label: 'תובנות AI' }]}
        onNavigate={onNavigate}
      />
    )}
    <SectionShell
      title="סיכומי הרצאות ותובנות הוראה"
      description="ניתוח AI של שיעורים: השוואת תכנית מול ביצוע, סיכום תוכן, ומשוב פדגוגי — מתוכנן לשלב 4."
      stageLabel="שלב 4"
      icon={<Sparkles className="w-7 h-7" />}
      color="purple"
      features={[
        'השוואת תכנית שיעור מול ביצוע בפועל',
        'סיכום אוטומטי של תכני ההרצאה',
        'זיהוי פערים ונושאים שדולגו',
        'משוב פדגוגי על קצב וכיסוי חומר',
        'שילוב עם שאלות וסקרים לאנליזה',
        'עיבוד אסינכרוני ברקע (Redis worker)',
        'ספק AI ניתן להחלפה (Gemini / Ollama)',
        'ריצה מלאה ללא עלות (Mock Provider)',
      ]}
    />
  </div>
);
