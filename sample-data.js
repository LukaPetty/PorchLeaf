/* Made-up data, so every page has something to show. Sam and Alex don't exist.
   Days count from today (0 = today, 1 = tomorrow), so the sample always looks current. Times are 24-hour.
   Lists and reminders are copied into your browser the first time you change them; "Start over" in Settings brings these back. */
export default {
  lists: {
    shopping: [
      {title: 'Milk'},
      {title: 'Coffee beans', quantity: '2 bags'},
      {title: 'Bananas', quantity: '6'},
      {title: 'Dish soap', notes: 'The unscented one'},
      {title: 'Olive oil', done: true}
    ],
    errands: [
      {title: 'Return library books'},
      {title: 'Pick up the dry cleaning', notes: 'Closes at 6'}
    ]
  },
  reminders: [
    {title: 'Water the plants', day: 1, time: '09:00'},
    {title: 'Trash to the curb', day: 2, time: '19:00', repeat: 'weekly'},
    {title: 'Call the dentist', day: 3, time: '10:30'}
  ],
  calendar: [
    {title: 'Dinner with Alex', day: 0, time: '18:30'},
    {title: 'Pick up groceries', day: 1, time: '17:30'},
    {title: 'Piano lesson', day: 3, time: '16:00'},
    {title: 'Movie night', day: 5, time: '20:00'}
  ],
  /* sky: clear, part, cloudy, rain, snow, storm or fog. "hours" starts with the current hour. */
  weather: {
    place: 'Anytown', unit: 'F', high: 61, low: 44, rain: 20,
    hours: [
      {temp: 55, sky: 'part'}, {temp: 54, sky: 'part'}, {temp: 53, sky: 'cloudy'}, {temp: 51, sky: 'cloudy'},
      {temp: 50, sky: 'rain'}, {temp: 49, sky: 'rain'}, {temp: 48, sky: 'cloudy'}, {temp: 47, sky: 'cloudy'},
      {temp: 46, sky: 'part'}, {temp: 45, sky: 'clear'}, {temp: 44, sky: 'clear'}, {temp: 46, sky: 'clear'}
    ]
  },
  /* For the extra block 'checks', if you turn it on. is: up, down, pending, care (maintenance), old or never. ago: seconds. */
  checks: [
    {name: 'Photo album', is: 'up', ago: 40},
    {name: 'Recipe box', is: 'up', ago: 55},
    {name: 'Music player', is: 'down', ago: 30}
  ],
  /* camera: an id from config.js. kind: person, animal or package. */
  events: [
    {id: 'e1', camera: 'one', kind: 'person', time: '08:12', says: 'A person in a yellow coat opens the gate.'},
    {id: 'e2', camera: 'two', kind: 'animal', time: '10:40', says: 'A cat walks between the plants.'},
    {id: 'e3', camera: 'one', kind: 'package', time: '13:05', says: 'A small box sits by the gate.'},
    {id: 'e4', camera: 'two', kind: 'person', time: '16:22', says: 'A person waters the vegetables.'},
    {id: 'e5', camera: 'one', kind: 'person', time: '18:49', says: 'A visitor waits at the gate.'}
  ]
};
