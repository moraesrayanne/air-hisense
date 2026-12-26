const TRY_AGAIN = 'Desligue o ar, espere alguns minutos e ligue de novo. Se o aviso voltar, procure a assistência técnica.'
const FAULTS: Record<string, { title: string; text: string }> = {
  f_e_waterfull: {
    title: 'Reservatório de água cheio',
    text: 'Desligue o ar, tire da tomada e esvazie a água pelo dreno. Mova o aparelho devagar e sem inclinar.',
  },
  f_e_intemp: { title: 'Falha no sensor de temperatura', text: TRY_AGAIN },
  f_e_incoiltemp: { title: 'Falha no sensor da serpentina interna', text: TRY_AGAIN },
  f_e_outcoiltemp: { title: 'Falha no sensor da serpentina externa', text: TRY_AGAIN },
  f_e_upmachine: { title: 'Falha na ventoinha de cima', text: TRY_AGAIN },
  f_e_dwmachine: { title: 'Falha na ventoinha de baixo', text: TRY_AGAIN },
}

/** The most specific fault first: f_e_push only repeats that there is one. */
export function faultOf(codes: string[]) {
  const known = Object.keys(FAULTS).find((code) => codes.includes(code))
  if (known) return FAULTS[known]
  return codes.length ? { title: 'O ar informou uma falha', text: TRY_AGAIN } : null
}
