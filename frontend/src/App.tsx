import { Link, Route, Routes } from 'react-router'
import { Inicio } from './paginas/Inicio'
import { NaoEncontrada } from './paginas/NaoEncontrada'

export function App() {
  return (
    <>
      <header>
        <Link to="/">Tino</Link>
      </header>
      <main>
        <Routes>
          <Route index element={<Inicio />} />
          <Route path="*" element={<NaoEncontrada />} />
        </Routes>
      </main>
    </>
  )
}
