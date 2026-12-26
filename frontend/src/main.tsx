import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource-variable/plus-jakarta-sans';
import '@fontsource-variable/fraunces';
import './styles/index.css';
import App from './App';
import { useAppStore } from './store/useAppStore';

if (import.meta.env.DEV) {
  // Dev-only handle for debugging the demo store from the browser console.
  (window as unknown as { __helpxStore?: typeof useAppStore }).__helpxStore = useAppStore;
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
