import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App';
import './index.css';

const container = document.getElementById('root');
if (!container) {
  throw new Error('Root element #root not found');
}

function showFatal(message: string) {
  container!.textContent = 'RENDER ERROR: ' + message;
}

window.addEventListener('error', (event) => {
  showFatal(event.message || 'unknown script error');
});
window.addEventListener('unhandledrejection', (event) => {
  showFatal(String(event.reason));
});

createRoot(container).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
