/** Design tokens live in src/styles/tokens.css; Tailwind only aliases them. */
/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // module colours (CLAUDE.md): used as small identity accents next to module names
        kisanmandi: '#2F7D32',
        khetisadhan: '#2A6F97',
        fasalmitra: '#B4690E',
        avsheshsetu: '#0F766E',
        yojanamitra: '#6D28D9',
        field: 'var(--field)',
        leaf: 'var(--leaf)',
        wheat: 'var(--wheat)',
        soil: 'var(--soil)',
        cream: 'var(--cream)',
        paper: 'var(--paper)',
        ink: 'var(--ink)',
        sky: 'var(--sky)',
        chilli: 'var(--chilli)',
        muted: 'var(--muted)',
        line: 'var(--line)',
        surface: 'var(--cream)',
        'tint-ok': 'var(--tint-ok)',
        'tint-info': 'var(--tint-info)',
        'tint-warn': 'var(--tint-warn)',
        'tint-err': 'var(--tint-err)',
      },
      fontFamily: { sans: ['var(--font)'] },
      minHeight: { touch: '48px' },
      minWidth: { touch: '48px' },
    },
  },
  plugins: [],
}
