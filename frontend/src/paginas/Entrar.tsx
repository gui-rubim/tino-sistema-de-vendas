import { Link, useNavigate } from 'react-router'
import { useEntrar } from '../api/acesso'
import { BotaoDeAcao, ErroDaAcao } from '../componentes/Acao'
import { Campo } from '../componentes/Campo'
import { Titulo } from '../componentes/Titulo'

/** Para quem tem uma empresa de verdade no sistema. A demonstração não precisa de senha. */
export function Entrar() {
  const ir = useNavigate()
  const entrar = useEntrar(() => ir('/painel'))
  return (
    <>
      <Titulo aba="Entrar">Entrar</Titulo>
      <form
        className="estreito"
        onSubmit={(evento) => {
          evento.preventDefault()
          // A senha vai como foi digitada, com espaço e tudo.
          const { empresa, email, senha } = Object.fromEntries(new FormData(evento.currentTarget)) as Record<string, string>
          entrar.mutate({ empresa: empresa ?? '', email: email ?? '', senha: senha ?? '' })
        }}
      >
        <Campo
          rotulo="Empresa"
          name="empresa"
          required
          minLength={3}
          maxLength={40}
          pattern="[a-zA-Z0-9]+(\-[a-zA-Z0-9]+)*"
          title="Letras, números e hífen"
          autoComplete="organization"
          autoCapitalize="none"
          dica="O apelido dela, sem espaços. Exemplo: papelaria-centro."
        />
        <Campo rotulo="E-mail" name="email" type="email" required maxLength={254} autoComplete="username" />
        <Campo rotulo="Senha" name="senha" type="password" required maxLength={128} autoComplete="current-password" />
        <ErroDaAcao acao={entrar} />
        <BotaoDeAcao acao={entrar} principal>
          Entrar
        </BotaoDeAcao>
      </form>
      <p>
        Só quer testar? <Link to="/">A demonstração não pede cadastro</Link>.
      </p>
    </>
  )
}
