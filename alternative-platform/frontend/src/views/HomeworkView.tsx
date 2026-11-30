import React from 'react';
import { FileText } from 'lucide-react';
import { SectionShell } from '../components/SectionShell';
import { Breadcrumbs } from '../components/Breadcrumbs';
import { NavigationSection } from '../types';

interface HomeworkViewProps {
  onNavigate: (section: NavigationSection) => void;
  embedded?: boolean;
}

export const HomeworkView: React.FC<HomeworkViewProps> = ({ onNavigate, embedded = false }) => (
  <div>
    {!embedded && (
      <Breadcrumbs
        items={[{ label: 'מטלות והגשות' }]}
        onNavigate={onNavigate}
      />
    )}
    <SectionShell
      title="מטלות והגשות"
      description="ניהול מטלות, הגשות קבוצתיות, חלון גרייס ומשוב AI על עבודות — מתוכנן לשלב 5."
      stageLabel="שלב 5"
      icon={<FileText className="w-7 h-7" />}
      color="amber"
      features={[
        'הגשה יחידנית, זוגית וקבוצתית',
        'ניהול קבוצות הגשה אוטומטי',
        'גרסאות הגשה עם הגנת concurrency',
        'חלון גרייס של 12 שעות',
        'ביקורת AI לפי קריטריונים מותאמים',
        'ציון AI מוצע vs. ציון רשמי',
        'ניתוח כלל-כיתתי אנונימי',
        'אינטגרציה עם MinIO לאחסון קבצים',
      ]}
    />
  </div>
);
