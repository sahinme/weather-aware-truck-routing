import { createTheme } from '@mui/material/styles'

// Deep teal from Spotter's brand header, warm amber as the accent.
export const theme = createTheme({
  palette: {
    mode: 'light',
    primary: { main: '#0b4f5f', dark: '#073846', light: '#3f7d8c', contrastText: '#fff' },
    secondary: { main: '#f2a516' },
    background: { default: '#f4f6f8', paper: '#ffffff' },
    text: { primary: '#14232b', secondary: '#5b6b75' },
    divider: 'rgba(20, 35, 43, 0.1)',
  },
  shape: { borderRadius: 10 },
  typography: {
    fontFamily: '"Inter Variable", "Inter", system-ui, -apple-system, "Segoe UI", sans-serif',
    h6: { fontWeight: 700, letterSpacing: '-0.01em' },
    subtitle1: { fontWeight: 600 },
    subtitle2: { fontWeight: 600 },
    button: { textTransform: 'none', fontWeight: 600 },
    overline: { fontWeight: 700, letterSpacing: '0.08em', lineHeight: 1.6 },
  },
  components: {
    MuiPaper: { styleOverrides: { root: { backgroundImage: 'none' } } },
    MuiCard: {
      defaultProps: { variant: 'outlined' },
      styleOverrides: { root: { borderColor: 'rgba(20, 35, 43, 0.12)' } },
    },
    MuiButton: { defaultProps: { disableElevation: true } },
    MuiTextField: { defaultProps: { size: 'small', fullWidth: true } },
    MuiChip: { styleOverrides: { root: { fontWeight: 600 } } },
    MuiTooltip: { defaultProps: { arrow: true } },
  },
})
