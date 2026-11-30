import React from 'react';
import { ChevronLeft, Home } from 'lucide-react';
import { NavigationSection } from '../types';

interface BreadcrumbItem {
  label: string;
  section?: NavigationSection;
}

interface BreadcrumbsProps {
  items: BreadcrumbItem[];
  onNavigate?: (section: NavigationSection) => void;
}

export const Breadcrumbs: React.FC<BreadcrumbsProps> = ({ items, onNavigate }) => {
  if (items.length === 0) return null;

  return (
    <nav aria-label="breadcrumb" className="flex items-center gap-1 text-xs text-slate-500 mb-6 flex-wrap">
      <button
        onClick={() => onNavigate?.('dashboard')}
        className="flex items-center gap-1 hover:text-ariel-accent transition-colors"
        aria-label="ראשי"
      >
        <Home className="w-3.5 h-3.5" />
      </button>

      {items.map((item, index) => {
        const isLast = index === items.length - 1;
        return (
          <React.Fragment key={index}>
            <ChevronLeft className="w-3 h-3 text-slate-300 flex-shrink-0" />
            {isLast || !item.section ? (
              <span className={`${isLast ? 'font-semibold text-slate-700' : ''}`}>
                {item.label}
              </span>
            ) : (
              <button
                onClick={() => item.section && onNavigate?.(item.section)}
                className="hover:text-ariel-accent transition-colors"
              >
                {item.label}
              </button>
            )}
          </React.Fragment>
        );
      })}
    </nav>
  );
};
