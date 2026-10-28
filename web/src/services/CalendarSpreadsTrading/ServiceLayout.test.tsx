import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";

import { ServiceLayout } from "./ServiceLayout";

it("shows the hub bar, the service name and the page tabs", () => {
  render(
    <MemoryRouter initialEntries={["/CalendarSpreadsTrading/today"]}>
      <Routes>
        <Route path="/CalendarSpreadsTrading" element={<ServiceLayout />}>
          <Route path="today" element={<p>today page</p>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
  expect(screen.getByRole("link", { name: "Options Trading Hub" })).toHaveAttribute("href", "/");
  expect(screen.getByText("Calendar Spreads Trading")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
  // Pages not rebuilt yet open the Streamlit app.
  expect(screen.getByRole("link", { name: "Regime" })).toHaveAttribute(
    "href",
    "http://127.0.0.1:8501/Regime",
  );
  expect(screen.getByRole("link", { name: "Sigma" })).toHaveAttribute(
    "href",
    "http://127.0.0.1:8501/Sigma_Calculator",
  );
  expect(screen.getByText("today page")).toBeInTheDocument();
});
