# Léman Jet

A 3D browser game on Lake Geneva: ride a jet ski, drive a supercar on the lakeside roads, fly a seaplane up the Rhône valley and over Gruyères, and go snowshoeing at Les Pléiades in winter.

Open `index.html` through a web server (GitHub Pages works). Opening the file straight from disk won't work, because the page loads `geo.json` with `fetch`.

Runs on WebGPU where the browser supports it, with an automatic WebGL 2 fallback. Uses [three.js](https://threejs.org) r187 from the jsDelivr CDN.

## Controls

- Touch: drag on the left to steer or walk, drag on the right to look, BOOST button.
- Keyboard: W A S D or the arrows, Shift to boost, C to switch vehicle, R to reset, Esc for the menu.

## Credits

- Shoreline and roads: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the Open Database Licence (ODbL).
- Swiss–French border traced from the Lake Geneva map at mapsgallery.com.
- three.js © three.js authors, MIT licence.
