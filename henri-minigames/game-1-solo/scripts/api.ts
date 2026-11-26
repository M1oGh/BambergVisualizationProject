import { FASTAPI_LINK } from "./config.js";
const fastapi_link : string = FASTAPI_LINK;

export const shuffle = (array : any[]) => {
  for (let i = array.length - 1; i > 0; i--) { 
    const j = Math.floor(Math.random() * (i + 1)); 
    [array[i], array[j]] = [array[j], array[i]]; 
  } 
  return array; 
}; 

export interface KeyLocationDB {
  loc_id: number,
  lat: number,
  lng: number
  name: string,
  category: string,
}

/**
 * 
 * @param n : Number of locations returned (if n > available locations, get all locations)
 * @param balanced : if true, return locations with less guesses than others (in 3 of 4 calls; otherwise random)
 * @returns an array of KeyLocationDB
 */
export async function getNKeyLocations(n: number, balanced : boolean) : Promise<KeyLocationDB[]> {
    // balanced: 3/4 chance to take the least guessed locations, 1/4 chance to fall through to a random pick
    if (balanced && Math.random() >= 1 / 4) {
        const cres = await fetch(`${fastapi_link}/key_locations/count?n=${n}`);
        const counted : (KeyLocationDB & { guess_count: number })[] = await cres.json();
        // drop guess_count so only the KeyLocationDB fields are returned
        return counted.map(({ loc_id, lat, lng, name, category }) => ({ loc_id, lat, lng, name, category }));
    }
    const res = await fetch(fastapi_link + "/key_locations");
    const kl_list : KeyLocationDB[] = shuffle(await res.json());
    let no = Math.min(n, kl_list.length);
    return kl_list.slice(0,no);
}

export interface UserGuessDB {
  user_id: number,
  location_id: number,
  lat: number,
  lng: number,
}

export interface UserDB {
  user_id: number,
  sid: string,
  username: string,
  created_at: string
}

export async function getUserByName(username: string) : Promise<UserDB> {
  const res = await fetch(fastapi_link + "/users/by-name/" + username);
  return res.json();
}

export async function getUserBySid(sid: string) : Promise<UserDB> {
  const res = await fetch(fastapi_link + "/users/by-sid/" + sid);
  return res.json();
}

export async function getGuesses() : Promise<UserGuessDB[]> {
  const res = await fetch(fastapi_link + "/h1_guesses");
  return res.json();
}

// All guesses for one key location, from every user.
export async function getGuessesForLocation(location_id: number) : Promise<UserGuessDB[]> {
  const res = await fetch(fastapi_link + "/h1_guesses/by-location/" + location_id);
  return res.json();
}

export async function postGuesses(guesses: UserGuessDB[]) {
  const res = await fetch(fastapi_link + "/h1_guesses", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(guesses),
  });
  if (!res.ok) {
    throw new Error(`postGuesses failed: ${res.status}`);
  }
}

export async function postUser(_sid: string, _username: string) {
  const res = await fetch(fastapi_link + "/users", {
    method : "POST", 
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      sid: _sid, username:  _username
    })})
  if (!res.ok) {
    throw new Error(`postUser failed: ${res.status}`);
  }
}