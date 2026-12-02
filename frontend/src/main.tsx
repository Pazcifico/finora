import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { I18nextProvider } from "react-i18next";
import { BrowserRouter, Route, Routes } from "react-router-dom";

import App from "./App";
import Finance from "./Finance";
import { Account, Credentials } from "./Identity";
import i18n from "./i18n";
import "./styles.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter><Routes>
          <Route path="/login" element={<Credentials key="login"/>}/>
          <Route path="/register" element={<Credentials key="register" register/>}/>
          <Route path="/account" element={<Account/>}/>
          <Route path="/finance/:section?" element={<Finance/>}/>
          <Route path="*" element={<App/>}/>
        </Routes></BrowserRouter>
      </QueryClientProvider>
    </I18nextProvider>
  </StrictMode>,
);
