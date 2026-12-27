/* Your dashboard's settings. Change a line, save the file and reload the page.
   The names and colors can also be changed on the Settings page; what you pick there stays in that browser and wins. */
export default {
  assistantName: 'PorchLeaf',          // shown on Home, in Chat and in the tab title
  yourName: 'Sam',                // used in the greeting
  tabs: ['home', 'chat', 'security', 'lists', 'settings'],            // the bar. Take one out to hide it; Home always stays
  tiles: ['calendar', 'weather', 'lists', 'reminders', 'security'],   // the blocks on Home, in this order. Extra ones: 'checks', 'adblock', 'gamemode'
  lists: [
    {id: 'shopping', name: 'Shopping'},
    {id: 'errands', name: 'Errands'}
  ],
  cameras: [                      // drawn pictures, shown until you connect real cameras (see the README). scene: gate, garden or workshop
    {id: 'one', name: 'Garden gate', scene: 'gate'},
    {id: 'two', name: 'Vegetable patch', scene: 'garden'},
    {id: 'three', name: 'Workshop', scene: 'workshop'}
  ],
  chatAddress: ''                 // your own chat page, like 'http://localhost:3000'. Empty shows the built-in demo chat
};
