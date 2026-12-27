import { Route, Routes } from 'react-router-dom'

import PublicLayout from '../layouts/PublicLayout.jsx'
import HomePage from '../features/system/HomePage.jsx'
import NotFoundPage from '../features/system/NotFoundPage.jsx'

export default function App() {
  return (
    <Routes>
      <Route element={<PublicLayout />}>
        <Route index element={<HomePage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
