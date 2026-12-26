/* What you see before you are signed in: setting up the house, an invite, or the sign-in. */
import {h} from '../controls.js';
import {houseLeaf} from '../drawings.js';
import {field, secretField, newSecretField, refusal, refuse, working} from '../parts.js';

const KINDS = {
  setup: {title: 'Set up your home', lead: 'You become the owner, and only the owner can invite people. The setup code is in the terminal where the server started.', button: 'Make this my home'},
  join: {title: 'You’re invited', lead: 'Pick a name and a password. After that, you share the lists and reminders of this home.', button: 'Join'},
  signin: {title: 'Welcome home', lead: 'Forgot your password? Ask the owner to remove you and send a new invite. The owner can set a new one on the computer that runs the server.', button: 'Sign in'}
};
export default function (main, {kind, invite, household, note = '', enter}) {
  const {title, lead, button} = KINDS[kind], logo = houseLeaf(); logo.classList.add('grow');
  const code = kind === 'setup' ? field('Setup code', {autocapitalize: 'characters', spellcheck: 'false', maxlength: '40'}) : null;
  const name = field('Your name', {autocomplete: 'username', autocapitalize: 'words', spellcheck: 'false', maxlength: '40'}), password = kind === 'signin' ? secretField('Password', 'current-password') : newSecretField('Password');
  const says = refusal(note), send = h('button', {class: 'b c full', type: 'submit'}, button); send.type = 'submit';
  const form = h('form', {class: 'card names'}, code?.el, name.el, password.el, says, send);
  form.addEventListener('submit', async e => {
    e.preventDefault(); if (send.disabled) return;
    const missing = [code, name, password].find(f => f && !f.input.value.trim()); if (missing) { refuse(missing, 'Fill this in first.'); return; }
    if (password.short?.()) { refuse(password, 'This password is too short. Use at least 12 characters.'); return; }
    await working(send, says, {...code && {code}, name, password, wrong: password}, async () => {
      const [who, secret] = [name.input.value, password.input.value];
      await (kind === 'setup' ? household.setup(code.input.value, who, secret) : kind === 'join' ? household.join(invite, who, secret) : household.signIn(who, secret));
      password.input.value = ''; enter();
    });
  });
  document.body.dataset.page = 'door';
  main.replaceChildren(h('header', {class: 'head home-head'}, h('span', {class: 'logo'}, logo), h('div', {class: 'head-text'}, h('h1', {tabindex: '-1'}, title))), form, h('p', {class: 'lead'}, lead));
}
