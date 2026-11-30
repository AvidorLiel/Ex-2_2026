/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#eef6ff',
          100: '#d9ebff',
          200: '#bcdbff',
          300: '#8ec4ff',
          400: '#59a2ff',
          500: '#327eff',
          600: '#1a5ff5',
          700: '#1349e1',
          800: '#163bb6',
          900: '#17368f',
          950: '#122257',
        },
        ariel: {
          blue: '#003366',
          navy: '#002244',
          accent: '#0066cc',
          light: '#f0f5fa',
          border: '#1a4a7a',
        }
      },
      fontFamily: {
        sans: ['Assistant', 'Rubik', 'system-ui', 'sans-serif'],
        display: ['Rubik', 'Assistant', 'system-ui', 'sans-serif'],
      },
      width: {
        sidebar: '260px',
      },
      boxShadow: {
        'card': '0 1px 3px 0 rgb(0 0 0 / 0.08), 0 1px 2px -1px rgb(0 0 0 / 0.08)',
        'card-hover': '0 4px 12px 0 rgb(0 0 0 / 0.12), 0 2px 6px -1px rgb(0 0 0 / 0.08)',
        'sidebar': '4px 0 24px 0 rgb(0 0 0 / 0.15)',
        'header': '0 1px 0 0 #e2e8f0, 0 2px 8px 0 rgb(0 0 0 / 0.04)',
      },
      keyframes: {
        shimmer: {
          '0%': { backgroundPosition: '-400px 0' },
          '100%': { backgroundPosition: '400px 0' },
        },
        fadeInUp: {
          from: { opacity: '0', transform: 'translateY(8px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        slideInRight: {
          from: { transform: 'translateX(100%)' },
          to: { transform: 'translateX(0)' },
        },
      },
      animation: {
        'shimmer': 'shimmer 1.5s infinite',
        'fade-in-up': 'fadeInUp 0.3s ease forwards',
        'slide-in-right': 'slideInRight 0.25s cubic-bezier(0.4,0,0.2,1) forwards',
      },
    },
  },
  plugins: [],
}
