/** Design tokens. Module colours are used consistently everywhere a module is referenced. */
/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        kisanmandi: '#2F7D32',
        khetisadhan: '#2A6F97',
        fasalmitra: '#B4690E',
        avsheshsetu: '#0F766E',
        yojanamitra: '#6D28D9',
        ink: '#1F2937',
        muted: '#5B6657',
        line: '#D7DBD2',
        surface: '#F7F9F5',
      },
      minHeight: { touch: '44px' },
      minWidth: { touch: '44px' },
    },
  },
  plugins: [],
}
